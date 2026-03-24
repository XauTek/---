from __future__ import annotations

import asyncio
import logging
import os
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import CommandStart
from aiogram.types import CallbackQuery, InlineKeyboardButton, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from openpyxl import load_workbook


DEFAULT_EXCEL_PATH = r"c:\Users\Пользователь\Downloads\Telegram Desktop\ТЗ на бота.xlsx"
BOT_TOKEN = "8771023421:AAHVtqNL6qIGH2jL3bkn4VlaqG9mNz2Z2xs"
SUCCESS_FALLBACK = "Ты умничка, посмотри на свою фоточку, где ты стройная"


@dataclass
class Step:
    text: str
    success_text: str


@dataclass
class EmotionalScenario:
    key: str
    label: str
    steps: List[Step]


@dataclass
class FoodScenario:
    key: str
    label: str
    lines: List[str]


@dataclass
class BotData:
    title: str
    main_question: str
    emotional_options: List[str]
    food_options: List[str]
    emotional_scenarios: Dict[str, EmotionalScenario]
    food_scenarios: Dict[str, FoodScenario]


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.upper().replace("Ё", "Е")).strip()


def parse_situation_key(header_text: str) -> str:
    cleaned = normalize(header_text)
    cleaned = cleaned.replace("СИТУАЦИЯ", "").replace("\"", "").replace("'", "").strip()
    cleaned = cleaned.replace("  ", " ")
    return cleaned


def build_match_index(keys: List[str]) -> Dict[str, str]:
    index = {}
    for key in keys:
        index[normalize(key)] = key
    return index


def match_scenario(option_text: str, scenario_keys: List[str]) -> Optional[str]:
    option_norm = normalize(option_text)
    if option_norm in scenario_keys:
        return scenario_keys[option_norm]

    for snorm, original in scenario_keys.items():
        if option_norm in snorm or snorm in option_norm:
            return original
    return None


def load_data_from_excel(path: str) -> BotData:
    wb = load_workbook(path, data_only=True)
    ws = wb[wb.sheetnames[0]]

    def cell(row: int, col: int) -> str:
        value = ws.cell(row=row, column=col).value
        if value is None:
            return ""
        return str(value).strip()

    title = cell(1, 1) or "Бот"
    main_question = cell(2, 1) or "Выбери вариант"

    emotional_options = [cell(r, 1) for r in range(3, 9) if cell(r, 1)]
    food_options = [cell(r, 2) for r in range(3, 12) if cell(r, 2)]

    emotional_scenarios: Dict[str, EmotionalScenario] = {}
    food_scenarios: Dict[str, FoodScenario] = {}

    current_emotional_key: Optional[str] = None
    current_food_key: Optional[str] = None

    for row in range(1, ws.max_row + 1):
        a = cell(row, 1)
        b = cell(row, 2)

        if not a and not b:
            continue

        norm_a = normalize(a) if a else ""

        if norm_a.startswith("СИТУАЦИЯ"):
            key = parse_situation_key(a)
            emotional_scenarios[key] = EmotionalScenario(key=key, label=key, steps=[])
            current_emotional_key = key
            current_food_key = None
            continue

        if norm_a.startswith("ЕДА ВНЕ ДОМА:"):
            key = normalize(a.split(":", 1)[1])
            food_scenarios[key] = FoodScenario(key=key, label=a, lines=[])
            current_food_key = key
            current_emotional_key = None
            continue

        if current_emotional_key:
            if a and not normalize(a).startswith("НЕ ПОМОГАЕТ") and "ФАЙЛ ВЛОЖИТЬ" not in normalize(a):
                success = SUCCESS_FALLBACK
                if b and normalize(b) not in {"ПОМОГЛО", "ВЫБИРАТЬ НЕ НАДО, ВЫВАЛИВАЮТСЯ СРАЗУ ВСЕ ВАРИАНТЫ"}:
                    success = b
                emotional_scenarios[current_emotional_key].steps.append(Step(text=a, success_text=success))
            continue

        if current_food_key:
            if a:
                food_scenarios[current_food_key].lines.append(a)
            continue

    return BotData(
        title=title,
        main_question=main_question,
        emotional_options=emotional_options,
        food_options=food_options,
        emotional_scenarios=emotional_scenarios,
        food_scenarios=food_scenarios,
    )


def build_keyboard(items: List[Tuple[str, str]], width: int = 2) -> InlineKeyboardBuilder:
    kb = InlineKeyboardBuilder()
    for text, data in items:
        kb.add(InlineKeyboardButton(text=text, callback_data=data))
    kb.adjust(width)
    return kb


def main_menu_kb() -> InlineKeyboardBuilder:
    return build_keyboard(
        [
            ("Чувствую, что еда берет верх", "opt:emo_group"),
            ("Предстоит кушать вне дома", "opt:food_group")
        ],
        width=2,
    )


class QABot:
    def __init__(self, data: BotData):
        self.data = data
        self.router = Router()
        self.user_state: Dict[int, Dict[str, object]] = {}

        self.emotional_choices = [
            "Хочется праздника",
            "Девочку расстроили",
            "Сейчас сорвусь",
            "Вечерний жор",
            "Хочется вкусного",
        ]
        self.food_choices = [
            "Пришли гости",
            "Ты пошла в гости",
            "День Рождения у коллеги",
            "Кафе с подругами",
            "Ресторан",
            "Коммандировка",
            "Самолет",
            "Угостили чем-то",
        ]

        self.emotional_index = build_match_index(list(self.data.emotional_scenarios.keys()))
        self.food_index = build_match_index(list(self.data.food_scenarios.keys()))
        self.food_aliases = {
            normalize("Ты пошла в гости"): normalize("ВЫ ПОШЛИ В ГОСТИ"),
            normalize("Самолет"): normalize("САМОЛЕТ"),
            normalize("Коммандировка"): normalize("КОММАНДИРОВКА"),
        }

        self.router.message.register(self.start, CommandStart())
        self.router.callback_query.register(self.handle_callback, F.data.startswith("opt:"))
        self.router.callback_query.register(self.handle_callback, F.data.startswith("emo:"))

    async def start(self, message: Message) -> None:
        kb = main_menu_kb()
        await message.answer(
            f"{self.data.title}\n\n{self.data.main_question}",
            reply_markup=kb.as_markup(),
        )

    async def show_main_menu(self, query: CallbackQuery) -> None:
        await query.message.edit_text(
            f"{self.data.title}\n\n{self.data.main_question}",
            reply_markup=main_menu_kb().as_markup(),
        )

    async def show_emotional_group(self, query: CallbackQuery) -> None:
        items = [(text, f"opt:emo:{idx}") for idx, text in enumerate(self.emotional_choices)]
        items.append(("В меню", "opt:menu"))
        kb = build_keyboard(items, width=1)
        await query.message.edit_text("Выбери ситуацию:", reply_markup=kb.as_markup())

    async def show_food_group(self, query: CallbackQuery) -> None:
        items = [(text, f"opt:food:{idx}") for idx, text in enumerate(self.food_choices)]
        items.append(("В меню", "opt:menu"))
        kb = build_keyboard(items, width=1)
        await query.message.edit_text("Выбери ситуацию вне дома:", reply_markup=kb.as_markup())

    async def start_emotional_scenario(self, query: CallbackQuery, option_text: str) -> None:
        key = match_scenario(option_text, self.emotional_index)
        if not key:
            await query.answer("Сценарий не найден", show_alert=True)
            return

        scenario = self.data.emotional_scenarios[key]
        if not scenario.steps:
            await query.answer("Для этой ситуации нет шагов", show_alert=True)
            return

        self.user_state[query.from_user.id] = {"scenario": key, "step": 0}
        await self.render_emotional_step(query, scenario, 0)

    async def render_emotional_step(self, query: CallbackQuery, scenario: EmotionalScenario, step_idx: int) -> None:
        step = scenario.steps[step_idx]
        kb = build_keyboard(
            [
                ("Помогло", "emo:ok"),
                ("Не помогает", "emo:next"),
                ("В меню", "opt:menu"),
            ],
            width=2,
        )
        await query.message.edit_text(step.text, reply_markup=kb.as_markup())

    async def complete_food_scenario(self, query: CallbackQuery, option_text: str) -> None:
        key = match_scenario(option_text, self.food_index)
        if not key:
            alias = self.food_aliases.get(normalize(option_text))
            if alias:
                key = self.food_index.get(alias)
        if not key:
            await query.answer("Сценарий не найден", show_alert=True)
            return

        scenario = self.data.food_scenarios[key]
        text = "\n\n".join(scenario.lines)
        kb = build_keyboard([("В меню", "opt:menu")], width=1)
        await query.message.edit_text(text, reply_markup=kb.as_markup())

    async def emotional_action(self, query: CallbackQuery, action: str) -> None:
        state = self.user_state.get(query.from_user.id)
        if not state:
            await query.answer("Начни с /start", show_alert=True)
            return

        scenario_key = state["scenario"]
        step_idx = int(state["step"])
        scenario = self.data.emotional_scenarios[str(scenario_key)]

        if action == "ok":
            success = scenario.steps[step_idx].success_text or SUCCESS_FALLBACK
            kb = build_keyboard([("В меню", "opt:menu")], width=1)
            self.user_state.pop(query.from_user.id, None)
            await query.message.edit_text(success, reply_markup=kb.as_markup())
            return

        next_idx = step_idx + 1
        if next_idx >= len(scenario.steps):
            kb = build_keyboard([("В меню", "opt:menu")], width=1)
            self.user_state.pop(query.from_user.id, None)
            await query.message.edit_text(
                "Если ничего не помогает, сделай паузу, подыши и вернись к меню.",
                reply_markup=kb.as_markup(),
            )
            return

        self.user_state[query.from_user.id]["step"] = next_idx
        await self.render_emotional_step(query, scenario, next_idx)

    async def handle_callback(self, query: CallbackQuery) -> None:
        data = query.data or ""

        if data == "opt:menu":
            await self.show_main_menu(query)
            await query.answer()
            return

        if data == "opt:emo_group":
            await self.show_emotional_group(query)
            await query.answer()
            return

        if data == "opt:food_group":
            await self.show_food_group(query)
            await query.answer()
            return

        if data.startswith("opt:emo:"):
            idx = int(data.split(":")[-1])
            option_text = self.emotional_choices[idx]
            await self.start_emotional_scenario(query, option_text)
            await query.answer()
            return

        if data.startswith("opt:food:"):
            idx = int(data.split(":")[-1])
            option_text = self.food_choices[idx]
            await self.complete_food_scenario(query, option_text)
            await query.answer()
            return

        if data.startswith("emo:"):
            action = data.split(":", 1)[1]
            await self.emotional_action(query, action)
            await query.answer()
            return

        await query.answer()


async def run() -> None:
    token = BOT_TOKEN.strip()
    if not token or token == "PASTE_YOUR_BOT_TOKEN_HERE":
        raise RuntimeError("Вставь токен в BOT_TOKEN в файле bot.py")

    excel_path = DEFAULT_EXCEL_PATH
    if not os.path.exists(excel_path):
        raise RuntimeError(f"Excel-файл не найден: {excel_path}")

    data = load_data_from_excel(excel_path)
    qa_bot = QABot(data)

    dp = Dispatcher()
    dp.include_router(qa_bot.router)

    bot = Bot(token=token)
    await dp.start_polling(bot)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run())
