from aiogram.fsm.state import State, StatesGroup


class BotStates(StatesGroup):
    ai_chat = State()      # AI suhbat rejimi holati
    book_search = State()  # Kitob qidirish rejimi holati
    article_search = State()  # Ilmiy maqola qidirish rejimi
    article_topic = State()   # Dissertatsiya mavzusini kiritish

