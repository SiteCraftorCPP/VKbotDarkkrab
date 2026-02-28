import logging
import os
import tempfile
import threading
import time

import requests
import vk_api
from vk_api.bot_longpoll import VkBotLongPoll, VkBotEventType
from vk_api.keyboard import VkKeyboard, VkKeyboardColor
from vk_api.upload import VkUpload
from vk_api.utils import get_random_id

from config import ADMIN_ID
from models import Community, Chat, BroadcastMessage
from db import get_session

logger = logging.getLogger(__name__)

ADMIN_CACHE_TTL = 300


# ---------------------------------------------------------------------------
#  Keyboards
# ---------------------------------------------------------------------------

def get_main_keyboard():
    keyboard = VkKeyboard(one_time=False)
    keyboard.add_button('Рассылка', color=VkKeyboardColor.PRIMARY)
    keyboard.add_button('Статус', color=VkKeyboardColor.SECONDARY)
    return keyboard.get_keyboard()


def get_cancel_keyboard():
    keyboard = VkKeyboard(one_time=False)
    keyboard.add_button('Отмена', color=VkKeyboardColor.NEGATIVE)
    return keyboard.get_keyboard()


# ---------------------------------------------------------------------------
#  CommunityWorker — один поток на одно сообщество
# ---------------------------------------------------------------------------

class CommunityWorker:
    def __init__(self, community_id: int, group_id: int, token: str, manager: 'BotManager'):
        self.community_id = community_id
        self.group_id = group_id
        self.token = token
        self.manager = manager

        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._admin_cache: dict[int, tuple[set[int] | None, float]] = {}

        self.vk_session = None
        self.vk = None
        self.upload = None

        try:
            self.vk_session = vk_api.VkApi(token=token)
            self.vk = self.vk_session.get_api()
            self.upload = VkUpload(self.vk_session)
        except Exception as e:
            logger.error(f'[Community {group_id}] Init failed: {e}')

    # -- lifecycle -----------------------------------------------------------

    def start(self):
        if not self.vk:
            logger.warning(f'[Community {self.group_id}] Skipped — VK API not initialized')
            return
        self._thread = threading.Thread(
            target=self._run, daemon=True, name=f'community-{self.group_id}',
        )
        self._thread.start()

    def stop(self):
        self._stop.set()

    # -- public api ----------------------------------------------------------

    def send_message(self, peer_id: int, text: str, attachment: str | None = None, keyboard=None):
        try:
            params: dict = {
                'peer_ids': peer_id,
                'message': text or '',
                'random_id': get_random_id(),
            }
            if attachment:
                params['attachment'] = attachment
            if keyboard:
                params['keyboard'] = keyboard

            result = self.vk.messages.send(**params)

            if isinstance(result, list) and result:
                item = result[0]
                if 'error' in item:
                    logger.error(f'[Community {self.group_id}] send → {peer_id}: {item["error"]}')
                    return None
                return {
                    'message_id': item.get('message_id'),
                    'cmid': item.get('conversation_message_id'),
                }
            return None
        except Exception as e:
            logger.error(f'[Community {self.group_id}] send → {peer_id} failed: {e}')
            return None

    def delete_message(self, peer_id: int, cmid: int | None = None,
                       message_id: int | None = None) -> bool:
        """
        Моментальное удаление сообщения.
        Выполняется синхронно для максимальной скорости реакции.
        """
        try:
            if cmid is not None:
                self.vk.messages.delete(
                    cmids=cmid, peer_id=peer_id,
                    delete_for_all=1, group_id=self.group_id,
                )
            elif message_id is not None:
                self.vk.messages.delete(
                    message_ids=message_id,
                    delete_for_all=1, group_id=self.group_id,
                )
            else:
                return False
            return True
        except Exception as e:
            logger.error(f'[Community {self.group_id}] delete in {peer_id} failed: {e}')
            return False

    def send_dm(self, user_id: int, text: str, keyboard=None):
        try:
            params = {
                'peer_id': user_id,
                'message': text,
                'random_id': get_random_id(),
            }
            if keyboard:
                params['keyboard'] = keyboard
            self.vk.messages.send(**params)
        except Exception as e:
            logger.error(f'[Community {self.group_id}] DM → {user_id} failed: {e}')

    def upload_photo(self, photo_bytes: bytes) -> str | None:
        if not self.upload:
            return None
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as f:
                f.write(photo_bytes)
                tmp = f.name

            photos = self.upload.photo_messages(photos=tmp)
            if photos:
                p = photos[0]
                ak = f"_{p['access_key']}" if p.get('access_key') else ''
                return f"photo{p['owner_id']}_{p['id']}{ak}"
        except Exception as e:
            logger.error(f'[Community {self.group_id}] photo upload failed: {e}')
        finally:
            if tmp:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
        return None

    # -- sync ----------------------------------------------------------------

    def sync_chats(self):
        if not self.vk:
            return
        session = get_session()
        try:
            offset = 0
            while True:
                try:
                    result = self.vk.messages.getConversations(
                        offset=offset, count=200, filter='all',
                        group_id=self.group_id,
                    )
                except Exception as e:
                    logger.error(f'[Community {self.group_id}] getConversations: {e}')
                    break

                items = result.get('items', [])
                if not items:
                    break

                for item in items:
                    peer_id = item.get('conversation', {}).get('peer', {}).get('id', 0)
                    if peer_id <= 2000000000:
                        continue

                    exists = session.query(Chat).filter_by(
                        community_id=self.community_id, peer_id=peer_id,
                    ).first()
                    if not exists:
                        session.add(Chat(
                            community_id=self.community_id,
                            peer_id=peer_id, is_active=True,
                        ))
                        logger.info(f'[Community {self.group_id}] chat {peer_id} discovered')

                offset += len(items)
                if offset >= result.get('count', 0):
                    break
                time.sleep(0.35)

            session.commit()
        except Exception as e:
            logger.error(f'[Community {self.group_id}] chat sync error: {e}')
            session.rollback()
        finally:
            session.close()

    # -- internal longpoll ---------------------------------------------------

    def _run(self):
        self.sync_chats()
        while not self._stop.is_set():
            try:
                longpoll = VkBotLongPoll(self.vk_session, self.group_id)
                for event in longpoll.listen():
                    if self._stop.is_set():
                        return
                    try:
                        self._handle_event(event)
                    except Exception as e:
                        logger.error(f'[Community {self.group_id}] event error: {e}')
            except Exception as e:
                err_str = str(e).lower()
                if 'longpoll' in err_str and ('not enabled' in err_str or '100' in err_str):
                    logger.error(
                        f'[Community {self.group_id}] Long Poll выключен. '
                        'Включи в VK: Управление сообществом → Работа с API → Long Poll API → Включить.',
                    )
                else:
                    logger.error(f'[Community {self.group_id}] longpoll error: {e}')
                if self._stop.is_set():
                    return
                time.sleep(5)

    def _handle_event(self, event):
        if event.type != VkBotEventType.MESSAGE_NEW:
            return

        msg = event.object.message
        peer_id = msg['peer_id']
        from_id = msg['from_id']

        if from_id == ADMIN_ID and peer_id == ADMIN_ID:
            self.manager.handle_admin_command(msg, self)
            return

        if peer_id > 2000000000:
            action = msg.get('action')
            if action:
                self._handle_chat_action(msg, action)
                return
            self._handle_chat_message(msg)

    def _handle_chat_action(self, msg, action):
        peer_id = msg['peer_id']
        if (
            action.get('type') == 'chat_invite_user'
            and action.get('member_id') == -self.group_id
        ):
            self._register_chat(peer_id)
            self._admin_cache.pop(peer_id, None)

    def _handle_chat_message(self, msg):
        """
        Удаляем только сообщения обычных участников.
        НЕ трогаем: бота (from_id < 0), админа (ADMIN_ID), админов беседы,
        и любые сообщества, добавленные в бота (все наши боты).
        """
        peer_id = msg['peer_id']
        from_id = msg['from_id']
        cmid = msg.get('conversation_message_id')

        if from_id <= 0:
            return
        if from_id == ADMIN_ID:
            return
        if from_id < 0 and abs(from_id) in self.manager.get_managed_group_ids():
            return

        admins = self._get_chat_admins(peer_id)
        if admins is None:
            return

        if from_id not in admins and cmid:
            self.delete_message(peer_id, cmid=cmid)

    def _get_chat_admins(self, peer_id: int) -> set[int] | None:
        now = time.time()
        cached = self._admin_cache.get(peer_id)
        if cached and (now - cached[1]) < ADMIN_CACHE_TTL:
            return cached[0]

        try:
            result = self.vk.messages.getConversationMembers(
                peer_id=peer_id, group_id=self.group_id,
            )
            admins: set[int] = set()
            for item in result.get('items', []):
                if item.get('is_admin') or item.get('is_owner'):
                    admins.add(item['member_id'])

            self._admin_cache[peer_id] = (admins, now)
            return admins

        except vk_api.exceptions.ApiError as e:
            if e.code == 917:
                self._admin_cache[peer_id] = (None, now)
                return None
            logger.error(f'[Community {self.group_id}] getConversationMembers({peer_id}): {e}')
            return None
        except Exception as e:
            logger.error(f'[Community {self.group_id}] admin check {peer_id}: {e}')
            return None

    def _register_chat(self, peer_id: int):
        session = get_session()
        try:
            existing = session.query(Chat).filter_by(
                community_id=self.community_id, peer_id=peer_id,
            ).first()
            if not existing:
                session.add(Chat(
                    community_id=self.community_id,
                    peer_id=peer_id, is_active=True,
                ))
                session.commit()
                logger.info(f'[Community {self.group_id}] chat {peer_id} registered')
            elif not existing.is_active:
                existing.is_active = True
                session.commit()
        except Exception as e:
            logger.error(f'[Community {self.group_id}] register chat {peer_id}: {e}')
            session.rollback()
        finally:
            session.close()


# ---------------------------------------------------------------------------
#  BotManager — координатор
# ---------------------------------------------------------------------------

class BotManager:
    def __init__(self):
        self.workers: dict[int, CommunityWorker] = {}
        self.admin_states: dict[int, dict] = {}
        self._lock = threading.Lock()

    # -- lifecycle -----------------------------------------------------------

    def start(self):
        from db import init_db
        from config import PRIMARY_TOKEN

        init_db()

        if PRIMARY_TOKEN:
            self._ensure_primary_community(PRIMARY_TOKEN)

        session = get_session()
        try:
            communities = session.query(Community).filter_by(is_active=True).all()
            if not communities:
                logger.warning(
                    'Нет сообществ. Задайте PRIMARY_TOKEN в .env',
                )
                return
            for comm in communities:
                self._start_worker(comm)
            logger.info(f'Бот запущен — {len(communities)} сообществ(о/а)')
        finally:
            session.close()

        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            logger.info('Остановка…')
            self.stop()

    def stop(self):
        for w in self.workers.values():
            w.stop()

    # -- admin commands ------------------------------------------------------

    def handle_admin_command(self, msg: dict, worker: CommunityWorker):
        from_id = msg['from_id']
        if from_id != ADMIN_ID:
            return

        text = (msg.get('text') or '').strip()
        cid = worker.community_id

        # Проверка payload, если он есть
        if msg.get('payload'):
            pass

        state = self.admin_states.get(cid, {}).get('state')

        # Если ждем ввода, но нажали "Отмена"
        if text.lower() == 'отмена':
            self.admin_states.pop(cid, None)
            worker.send_dm(ADMIN_ID, 'Отменена.', keyboard=get_main_keyboard())
            return

        if state == 'awaiting_broadcast':
            self.admin_states.pop(cid, None)
            self._do_broadcast(msg, worker)
            return

        lower = text.lower()

        if lower in ('/рассылка', '/broadcast', 'рассылка'):
            self.admin_states[cid] = {'state': 'awaiting_broadcast'}
            worker.send_dm(ADMIN_ID, 'Отправьте креатив.', keyboard=get_cancel_keyboard())
            return

        if lower in ('/статус', '/status', 'статус'):
            self._send_status(worker)
            return

        # Неизвестная команда — показываем меню (VK не принимает пустое сообщение)
        worker.send_dm(ADMIN_ID, '—', keyboard=get_main_keyboard())

    # -- broadcast -----------------------------------------------------------

    def _do_broadcast(self, msg: dict, admin_worker: CommunityWorker):
        text = msg.get('text', '') or ''
        attachments = msg.get('attachments', [])

        photo_bytes: bytes | None = None
        for att in attachments:
            if att.get('type') == 'photo':
                sizes = att['photo'].get('sizes', [])
                if sizes:
                    best = max(sizes, key=lambda s: s.get('width', 0) * s.get('height', 0))
                    try:
                        resp = requests.get(best['url'], timeout=30)
                        resp.raise_for_status()
                        photo_bytes = resp.content
                    except Exception as e:
                        logger.error(f'Photo download failed: {e}')
                break

        broadcast_text = f'@all\n{text}' if text else '@all'

        session = get_session()
        total_sent = 0
        total_errors = 0

        try:
            communities = session.query(Community).filter_by(is_active=True).all()

            for comm in communities:
                worker = self.workers.get(comm.id)
                if not worker or not worker.vk:
                    continue

                attachment = None
                if photo_bytes:
                    attachment = worker.upload_photo(photo_bytes)

                chats = session.query(Chat).filter_by(
                    community_id=comm.id, is_active=True,
                ).all()

                for chat in chats:
                    try:
                        result = worker.send_message(chat.peer_id, broadcast_text, attachment)

                        if result:
                            session.add(BroadcastMessage(
                                community_id=comm.id,
                                peer_id=chat.peer_id,
                                message_id=result.get('message_id'),
                                conversation_message_id=result.get('cmid'),
                            ))
                            total_sent += 1
                        else:
                            total_errors += 1

                        time.sleep(0.1)
                    except Exception as e:
                        logger.error(
                            f'Broadcast → {chat.peer_id} (community {comm.group_id}): {e}',
                        )
                        total_errors += 1

            session.commit()
        except Exception as e:
            logger.error(f'Broadcast error: {e}')
            session.rollback()
        finally:
            session.close()

        admin_worker.send_dm(ADMIN_ID, 'Рассылка завершена.', keyboard=get_main_keyboard())

    # -- status --------------------------------------------------------------

    def _send_status(self, worker: CommunityWorker):
        session = get_session()
        try:
            communities = session.query(Community).filter_by(is_active=True).all()
            if not communities:
                worker.send_dm(ADMIN_ID, 'Бесед: 0', keyboard=get_main_keyboard())
                return
            total_chats = sum(
                session.query(Chat).filter_by(community_id=c.id, is_active=True).count()
                for c in communities
            )
            lines = [f'Бесед: {total_chats}']
            for comm in communities:
                n = session.query(Chat).filter_by(community_id=comm.id, is_active=True).count()
                lines.append(f'✅ {comm.name} — {n}')
            worker.send_dm(ADMIN_ID, '\n'.join(lines), keyboard=get_main_keyboard())
        except Exception as e:
            logger.error(f'Status error: {e}')
            worker.send_dm(ADMIN_ID, f'Ошибка: {e}', keyboard=get_main_keyboard())
        finally:
            session.close()

    # -- helpers -------------------------------------------------------------

    _managed_group_ids_cache: set[int] = set()
    _managed_group_ids_ts: float = 0
    _MANAGED_IDS_TTL = 30

    def get_managed_group_ids(self) -> set[int]:
        """ID всех сообществ, которыми управляет бот (чтобы не удалять их сообщения)."""
        now = time.time()
        if now - self._managed_group_ids_ts > self._MANAGED_IDS_TTL:
            session = get_session()
            try:
                rows = session.query(Community.group_id).filter_by(is_active=True).all()
                self._managed_group_ids_cache = {r[0] for r in rows}
                self._managed_group_ids_ts = now
            except Exception as e:
                logger.error(f'get_managed_group_ids: {e}')
            finally:
                session.close()
        return self._managed_group_ids_cache

    def _start_worker(self, community: Community):
        worker = CommunityWorker(
            community.id, community.group_id, community.token, self,
        )
        with self._lock:
            self.workers[community.id] = worker
        worker.start()

    def _ensure_primary_community(self, token: str):
        info = self._validate_token(token)
        if not info:
            logger.error('PRIMARY_TOKEN невалиден')
            return

        session = get_session()
        try:
            exists = session.query(Community).filter_by(group_id=info['group_id']).first()
            if not exists:
                session.add(Community(
                    group_id=info['group_id'],
                    token=token,
                    name=info['name'],
                    is_active=True,
                ))
                session.commit()
                logger.info(f'Primary community added: {info["name"]} (id={info["group_id"]})')
        except Exception as e:
            logger.error(f'Primary community init: {e}')
            session.rollback()
        finally:
            session.close()

    @staticmethod
    def _validate_token(token: str) -> dict | None:
        try:
            vk_session = vk_api.VkApi(token=token)
            vk = vk_session.get_api()
            result = vk.groups.getById()

            if isinstance(result, dict):
                groups = result.get('groups', [])
            elif isinstance(result, list):
                groups = result
            else:
                return None

            if groups:
                g = groups[0]
                return {'group_id': g['id'], 'name': g.get('name', '')}
        except Exception as e:
            logger.error(f'Token validation: {e}')
        return None
