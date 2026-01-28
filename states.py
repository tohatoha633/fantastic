from aiogram.fsm.state import State, StatesGroup

class AddAnimeState(StatesGroup):
    waiting_for_title = State()
    waiting_for_desc = State()
    waiting_for_photo = State()
    waiting_for_video = State()
    waiting_for_next_ep_decision = State()
    waiting_for_channels = State()

class AddEpisodeState(StatesGroup):
    waiting_for_anime_name = State() # Qaysi animega qism qo'shish kerak?
    waiting_for_episode_number = State()
    waiting_for_video = State()

class DeleteAnimeState(StatesGroup):
    waiting_for_name = State()

class BroadcastState(StatesGroup):
    waiting_for_message = State()
    waiting_for_pin_decision = State()

class ChangeChannelState(StatesGroup):
    waiting_for_channel = State()
    waiting_for_url = State()

class AddChannelState(StatesGroup):
    waiting_for_name = State()
    waiting_for_id = State()

class AddMandatoryChannelState(StatesGroup):
    waiting_for_id = State()
    waiting_for_title = State()
    waiting_for_url = State()

class AddAdminState(StatesGroup):
    waiting_for_id = State()