"""優先順位付き科学電卓。88224646== で CALC BREAKOUT を起動。"""

import asyncio
import colorsys
import math
import time
from dataclasses import dataclass, field
from decimal import Decimal, DecimalException, localcontext

import flet as ft


@dataclass
class CalculatorState:
    display: str = "0"
    exact_value: Decimal | None = None
    tokens: list = field(default_factory=list)
    start_new_number: bool = True
    operand_ready: bool = True
    last_operator: str | None = None
    last_operand: Decimal | None = None
    expression: str = ""
    error: bool = False
    angle_mode: str = "DEG"

    def reset(self):
        # ACを押しても角度単位の設定は維持する。
        mode = self.angle_mode
        self.__dict__.update(CalculatorState(angle_mode=mode).__dict__)

    @staticmethod
    def format_number(value: Decimal) -> str:
        if not value.is_finite():
            raise ArithmeticError("計算できません")
        if value == 0:
            return "0"
        rounded = Decimal(format(value, ".12g"))
        if Decimal("1e-9") <= abs(rounded) < Decimal("1e12"):
            text = format(rounded, "f")
        else:
            text = format(rounded, ".12g").lower()
        mantissa, separator, exponent = text.partition("e")
        if "." in mantissa:
            mantissa = mantissa.rstrip("0").rstrip(".")
        return mantissa + (separator + exponent if separator else "")

    @staticmethod
    def calculate(left: Decimal, operator: str, right: Decimal) -> Decimal:
        if operator == "+":
            return left + right
        if operator == "-":
            return left - right
        if operator == "*":
            return left * right
        if operator == "/":
            return left / right
        if operator == "^":
            if abs(right) > 10000:
                raise ValueError("指数が大きすぎます")
            return left ** right
        raise ValueError("未対応の演算子です")

    @classmethod
    def evaluate(cls, tokens):
        """数と演算子のスタックで優先順位を処理する。evalは使用しない。"""
        values, operators = [], []
        precedence = {"+": 1, "-": 1, "*": 2, "/": 2, "^": 3}
        last_operator, last_operand = None, None

        def reduce_once():
            nonlocal last_operator, last_operand
            operator = operators.pop()
            right, left = values.pop(), values.pop()
            values.append(cls.calculate(left, operator, right))
            last_operator, last_operand = operator, right

        for token in tokens:
            if isinstance(token, Decimal):
                values.append(token)
            else:
                # 累乗だけ右結合: 2 ^ 3 ^ 2 = 2 ^ (3 ^ 2)。
                while operators and (precedence[operators[-1]] > precedence[token]
                                     or (precedence[operators[-1]] == precedence[token]
                                         and token != "^")):
                    reduce_once()
                operators.append(token)
        while operators:
            reduce_once()
        if len(values) != 1:
            raise ValueError("式を確認してください")
        return values[0], last_operator, last_operand

    @staticmethod
    def operator_label(operator):
        return {"*": "×", "/": "÷", "-": "−", "^": "^"}.get(operator, operator)

    def tokens_text(self, tokens):
        return " ".join(self.format_number(t) if isinstance(t, Decimal)
                        else self.operator_label(t) for t in tokens)

    def number(self):
        # 表示の12桁丸めとは別に、計算結果と定数の精度を保持する。
        return self.exact_value if self.exact_value is not None else Decimal(self.display)

    def refresh_expression(self):
        tokens = self.tokens + ([self.number()] if self.operand_ready else [])
        self.expression = self.tokens_text(tokens) if self.tokens else ""

    def press(self, key: str):
        key = {"×": "*", "÷": "/", "−": "-", "＋": "+", "＝": "=",
               "Enter": "=", "Numpad Enter": "=", "Escape": "AC",
               "Backspace": "⌫", "xʸ": "^", "eˣ": "exp", "10ˣ": "10^x"}.get(key, key)
        if key in ("DEG", "RAD"):
            self.angle_mode = "RAD" if self.angle_mode == "DEG" else "DEG"
            return
        if key == "AC":
            self.reset()
            return
        if self.error:
            if (len(key) == 1 and key in "0123456789") or key in (".", "π", "e"):
                self.reset()
            else:
                return
        try:
            with localcontext() as context:
                context.prec = 28
                context.Emax = 9999
                context.Emin = -9999
                if len(key) == 1 and key in "0123456789":
                    self.input_digit(key)
                elif key == ".":
                    self.begin_entry()
                    if "." not in self.display:
                        self.display += "."
                    self.exact_value = None
                    self.refresh_expression()
                elif key in ("+", "-", "*", "/", "^"):
                    self.select_operator(key)
                elif key == "=":
                    self.equals()
                elif key == "+/-":
                    self.change_sign()
                elif key == "%":
                    self.percent()
                elif key in ("x²", "√", "1/x", "sin", "cos", "tan", "log", "ln", "exp", "10^x"):
                    self.scientific(key)
                elif key in ("π", "e"):
                    self.set_value(Decimal(str(math.pi)) if key == "π" else Decimal(1).exp())
                elif key == "⌫":
                    self.backspace()
        except (DecimalException, ArithmeticError, ValueError):
            self.reset()
            self.display = "Error"
            self.expression = "定義域・ゼロ除算・数の大きさを確認。ACで再開"
            self.error = True

    def begin_entry(self):
        if self.start_new_number:
            self.display = "0"
            self.exact_value = None
            self.start_new_number = False
            self.operand_ready = True
            if not self.tokens:
                self.last_operator = None
                self.last_operand = None
                self.expression = ""

    def input_digit(self, digit):
        self.begin_entry()
        self.exact_value = None
        if self.display in ("0", "-0"):
            self.display = ("-" if self.display.startswith("-") else "") + digit
        elif sum(c.isdigit() for c in self.display) < 12:
            self.display += digit
        self.refresh_expression()

    def select_operator(self, operator):
        if self.tokens and not self.operand_ready:
            self.tokens[-1] = operator
        else:
            if len(self.tokens) >= 99:
                raise ValueError("式が長すぎます")
            self.tokens.extend([self.number(), operator])
        self.start_new_number = True
        self.operand_ready = False
        self.last_operator = self.last_operand = None
        self.refresh_expression()

    def equals(self):
        if self.tokens:
            tokens = self.tokens + [self.number()]
            answer, operator, operand = self.evaluate(tokens)
            expression = self.tokens_text(tokens) + " ="
            self.tokens.clear()
            self.last_operator, self.last_operand = operator, operand
        elif self.last_operator is not None:
            left = self.number()
            answer = self.calculate(left, self.last_operator, self.last_operand)
            expression = self.tokens_text([left, self.last_operator, self.last_operand]) + " ="
        else:
            self.start_new_number = True
            return
        self.display = self.format_number(answer)
        self.exact_value = answer
        self.expression = expression
        self.start_new_number = True
        self.operand_ready = True

    def set_value(self, value):
        self.display = self.format_number(value)
        self.exact_value = value
        self.operand_ready = True
        self.start_new_number = True
        self.last_operator = self.last_operand = None
        self.refresh_expression()

    def change_sign(self):
        if not self.operand_ready:
            self.begin_entry()
        self.display = self.display[1:] if self.display.startswith("-") else "-" + self.display
        if self.exact_value is not None:
            self.exact_value = -self.exact_value
        self.start_new_number = self.exact_value is not None
        self.operand_ready = True
        self.last_operator = self.last_operand = None
        self.refresh_expression()

    def percent(self):
        current = self.number()
        if self.tokens and self.tokens[-1] in ("+", "-"):
            base, _, _ = self.evaluate(self.tokens[:-1])
            current = base * current / 100
        else:
            current /= 100
        self.set_value(current)

    def scientific(self, key):
        current = self.number()
        if key == "x²":
            answer = current * current
        elif key == "√":
            answer = current.sqrt()
        elif key == "1/x":
            answer = Decimal(1) / current
        elif key in ("log", "ln"):
            if current <= 0:
                raise ValueError("対数は正の数のみ")
            answer = current.log10() if key == "log" else current.ln()
        elif key in ("exp", "10^x"):
            if abs(current) > 10000:
                raise ValueError("指数が大きすぎます")
            answer = current.exp() if key == "exp" else Decimal(10) ** current
        else:
            value = current % 360 if self.angle_mode == "DEG" else current
            angle = math.radians(float(value)) if self.angle_mode == "DEG" else float(value)
            if not math.isfinite(angle):
                raise ValueError("角度が大きすぎます")
            if key == "tan" and abs(math.cos(angle)) < 1e-12:
                raise ValueError("tanはこの角度で定義されません")
            result = {"sin": math.sin, "cos": math.cos, "tan": math.tan}[key](angle)
            # 直角のsin/cosに浮動小数点の微小な誤差を表示しない。
            if self.angle_mode == "DEG" and value % 90 == 0:
                result = round(result)
            answer = Decimal(str(result))
        self.set_value(answer)
        if not self.tokens:
            unit = f" {self.angle_mode}" if key in ("sin", "cos", "tan") else ""
            self.expression = f"{key}({self.format_number(current)}{unit})"

    def backspace(self):
        if self.start_new_number:
            return
        self.display = self.display[:-1]
        self.exact_value = None
        if self.display in ("", "-"):
            self.display = "0"
        self.refresh_expression()


@dataclass
class SecretCode:
    sequence: str = "88224646=="
    buffer: str = ""

    def feed(self, key):
        key = {"Enter": "=", "Numpad Enter": "=", "＝": "="}.get(key, key)
        if len(key) != 1 or key not in "0123456789=":
            self.buffer = ""
            return False
        self.buffer = (self.buffer + key)[-len(self.sequence):]
        if self.buffer == self.sequence:
            self.buffer = ""
            return True
        return False


@dataclass
class Brick:
    x: float
    y: float
    width: float
    height: float
    label: str
    alive: bool = True


class BreakoutState:
    """Fletに依存しないブロック崩しの物理とゲーム状態。"""

    width, height = 360, 420
    paddle_width, paddle_height, paddle_y = 94, 16, 378
    radius = 9

    def __init__(self):
        self.reset()

    def reset(self):
        self.score, self.lives = 0, 3
        self.paddle_x = (self.width - self.paddle_width) / 2
        self.bricks = []
        rows = [["AC", "+/-", "%", "÷"], ["7", "8", "9", "×"],
                ["4", "5", "6", "−"], ["1", "2", "3", "+"], ["0", ".", "="]]
        for row_index, row in enumerate(rows):
            column = 0
            for label in row:
                span = 2 if label == "0" else 1
                self.bricks.append(Brick(12 + column * 86, 24 + row_index * 43,
                                         78 + (span - 1) * 86, 34, label))
                column += span
        self.reset_ball()

    def reset_ball(self):
        self.ball_x = self.paddle_x + self.paddle_width / 2
        self.ball_y = self.paddle_y - self.radius - 2
        self.velocity_x, self.velocity_y = 140.0, -220.0
        self.status = "ready"

    def move_paddle(self, delta):
        self.paddle_x = max(0, min(self.width - self.paddle_width, self.paddle_x + delta))
        if self.status == "ready":
            self.ball_x = self.paddle_x + self.paddle_width / 2

    def launch_or_pause(self):
        if self.status in ("ready", "paused"):
            self.status = "playing"
        elif self.status == "playing":
            self.status = "paused"

    def step(self, dt):
        if self.status != "playing":
            return
        # 大きな時間差でもブロックをすり抜けないよう、細かく分割する。
        dt = max(0.0, min(dt, 0.05))
        steps = max(1, math.ceil(dt / (1 / 120)))
        for _ in range(steps):
            if self.status != "playing":
                break
            self._step(dt / steps)

    def _step(self, dt):
        old_x, old_y = self.ball_x, self.ball_y
        self.ball_x += self.velocity_x * dt
        self.ball_y += self.velocity_y * dt
        r = self.radius
        if self.ball_x < r:
            self.ball_x, self.velocity_x = r, abs(self.velocity_x)
        elif self.ball_x > self.width - r:
            self.ball_x, self.velocity_x = self.width - r, -abs(self.velocity_x)
        if self.ball_y < r:
            self.ball_y, self.velocity_y = r, abs(self.velocity_y)

        if (self.velocity_y > 0 and old_y + r <= self.paddle_y
                and self.ball_y + r >= self.paddle_y
                and self.paddle_x - r <= self.ball_x <= self.paddle_x + self.paddle_width + r):
            offset = (self.ball_x - (self.paddle_x + self.paddle_width / 2)) / (self.paddle_width / 2)
            angle = max(-1, min(1, offset)) * math.radians(62)
            speed = min(400, math.hypot(self.velocity_x, self.velocity_y))
            self.velocity_x = speed * math.sin(angle)
            self.velocity_y = -speed * math.cos(angle)
            self.ball_y = self.paddle_y - r

        for brick in self.bricks:
            if not brick.alive:
                continue
            nearest_x = max(brick.x, min(self.ball_x, brick.x + brick.width))
            nearest_y = max(brick.y, min(self.ball_y, brick.y + brick.height))
            if (self.ball_x - nearest_x) ** 2 + (self.ball_y - nearest_y) ** 2 > r ** 2:
                continue
            brick.alive = False
            self.score += 10
            if old_y - r >= brick.y + brick.height:
                self.ball_y, self.velocity_y = brick.y + brick.height + r, abs(self.velocity_y)
            elif old_y + r <= brick.y:
                self.ball_y, self.velocity_y = brick.y - r, -abs(self.velocity_y)
            elif old_x < brick.x:
                self.ball_x, self.velocity_x = brick.x - r, -abs(self.velocity_x)
            else:
                self.ball_x, self.velocity_x = brick.x + brick.width + r, abs(self.velocity_x)
            break

        if not any(b.alive for b in self.bricks):
            self.status = "won"
        elif self.ball_y - r > self.height:
            self.lives -= 1
            if self.lives == 0:
                self.status = "over"
            else:
                self.reset_ball()


@ft.control
class CalcButton(ft.Button):
    expand: int = field(default_factory=lambda: 1)
    height: int = 54
    style: ft.ButtonStyle = field(default_factory=lambda: ft.ButtonStyle(
        shape=ft.RoundedRectangleBorder(radius=26),
        text_style=ft.TextStyle(size=22), padding=0,
    ))


@ft.control
class DigitButton(CalcButton):
    bgcolor: ft.Colors = ft.Colors.WHITE_24
    color: ft.Colors = ft.Colors.WHITE


@ft.control
class ActionButton(CalcButton):
    bgcolor: ft.Colors = ft.Colors.ORANGE
    color: ft.Colors = ft.Colors.WHITE


@ft.control
class ExtraActionButton(CalcButton):
    bgcolor: ft.Colors = ft.Colors.BLUE_GREY_100
    color: ft.Colors = ft.Colors.BLACK


@ft.control
class ScienceButton(CalcButton):
    height: int = 40
    bgcolor: str = "#222631"
    color: str = "#d6d9e7"
    style: ft.ButtonStyle = field(default_factory=lambda: ft.ButtonStyle(
        shape=ft.RoundedRectangleBorder(radius=13),
        text_style=ft.TextStyle(size=16), padding=0,
    ))


@ft.control
class CalcApp(ft.Container):
    def init(self):
        self.state = CalculatorState()
        self.secret = SecretCode()
        self.game = BreakoutState()
        self.game_active = False
        self.game_task = None
        self.width = 400
        self.bgcolor = "#08090d"
        self.border_radius = ft.BorderRadius.all(26)
        self.padding = 20
        self.expression = ft.Text("", size=13, color="#9298ac", text_align=ft.TextAlign.RIGHT,
                                  max_lines=2, overflow=ft.TextOverflow.ELLIPSIS, expand=True)
        self.result = ft.Text("0", size=48, color=ft.Colors.WHITE,
                              text_align=ft.TextAlign.RIGHT, max_lines=1)
        self.mode_button = ScienceButton(content="DEG", color="#ffb74d", on_click=self.button_clicked)

        self.calculator_view = ft.Column(spacing=9, controls=[
            ft.Row(controls=[ft.Text("CALCULATOR", size=12, color="#9298ac"),
                             ft.Text("SCIENTIFIC", size=10, color="#ffb74d")],
                   alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            ft.Container(height=44, content=ft.Row(controls=[self.expression])),
            ft.Row(controls=[self.result], alignment=ft.MainAxisAlignment.END),
            ft.Row(controls=[self.mode_button] + [
                ScienceButton(content=k, on_click=self.button_clicked) for k in ("sin", "cos", "tan")]),
            self.make_science_row(["log", "ln", "eˣ", "10ˣ"]),
            self.make_science_row(["x²", "√", "1/x", "xʸ"]),
            ft.Row(controls=[ScienceButton(content="π", on_click=self.button_clicked),
                             ScienceButton(content="e", on_click=self.button_clicked),
                             ScienceButton(content="⌫", expand=2, on_click=self.button_clicked)]),
            ft.Row(controls=[ExtraActionButton(content=k, on_click=self.button_clicked)
                             for k in ("AC", "+/-", "%")] + [
                                 ActionButton(content="÷", on_click=self.button_clicked)]),
            self.make_digit_row(["7", "8", "9"], "×"),
            self.make_digit_row(["4", "5", "6"], "−"),
            self.make_digit_row(["1", "2", "3"], "+"),
            ft.Row(controls=[DigitButton(content="0", expand=2, on_click=self.button_clicked),
                             DigitButton(content=".", on_click=self.button_clicked),
                             ActionButton(content="=", on_click=self.button_clicked)]),
            ft.Text("log = log₁₀   ·   ln = logₑ   ·   xʸ = 累乗", size=11, color="#9298ac"),
            ft.Text("関数は数値を入力してから押す   /   演算の優先順位に対応", size=10, color="#9298ac"),
        ])
        self.content = self.calculator_view

    def make_science_row(self, keys):
        return ft.Row(controls=[ScienceButton(content=k, on_click=self.button_clicked) for k in keys])

    def make_digit_row(self, keys, operator):
        return ft.Row(controls=[DigitButton(content=k, on_click=self.button_clicked) for k in keys]
                      + [ActionButton(content=operator, on_click=self.button_clicked)])

    def button_clicked(self, e):
        self.handle_key(e.control.content)

    def keyboard_clicked(self, e):
        if e.ctrl or e.meta or e.alt:
            return
        self.handle_key(e.key)

    def handle_key(self, key):
        if self.game_active:
            self.handle_game_key(key)
            return
        if self.secret.feed(key):
            self.enter_game()
            return
        self.state.press(key)
        self.sync_calculator()
        self.update()

    def sync_calculator(self):
        self.result.value = self.state.display
        self.expression.value = self.state.expression
        self.result.size = 48 if len(self.state.display) <= 10 else 32
        self.mode_button.content = self.state.angle_mode

    def build_game_view(self):
        self.score_text = ft.Text("", size=14, color="#f7f7ff")
        self.game_message = ft.Text("", size=12, color="#cfdaed", max_lines=2)
        self.brick_controls = []
        operators = {"÷", "×", "−", "+", "="}
        for brick in self.game.bricks:
            color = "#ff9f0a" if brick.label in operators else (
                "#c1c9df" if brick.label in ("AC", "+/-", "%") else "#34435f")
            self.brick_controls.append(ft.Container(
                left=brick.x, top=brick.y, width=brick.width, height=brick.height,
                bgcolor=color, border_radius=13, alignment=ft.Alignment.CENTER,
                content=ft.Text(brick.label, size=18,
                                color="#12131c" if brick.label in ("AC", "+/-", "%") else "#ffffff"),
            ))
        self.ball_control = ft.Container(width=18, height=18, border_radius=9, bgcolor="#ffffff",
            alignment=ft.Alignment.CENTER, content=ft.Text("8", size=12, color="#14101c", weight=ft.FontWeight.BOLD))
        self.paddle_control = ft.Container(width=self.game.paddle_width, height=self.game.paddle_height,
            top=self.game.paddle_y, bgcolor="#e7e9ff", border_radius=8,
            alignment=ft.Alignment.CENTER, content=ft.Text("0   =   0", size=10, color="#17142d"))
        self.arena = ft.Stack(width=self.game.width, height=self.game.height,
            controls=self.brick_controls + [self.paddle_control, self.ball_control],
            clip_behavior=ft.ClipBehavior.HARD_EDGE)
        self.launch_button = ScienceButton(content="発射 / 停止", on_click=self.game_launch)
        return ft.Column(spacing=10, controls=[
            ft.Row(controls=[ft.Text("CALC BREAKOUT", size=18, color="#ffffff", weight=ft.FontWeight.BOLD),
                             ScienceButton(content="戻る", expand=False, width=64, on_click=self.exit_game)],
                   alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            self.score_text,
            ft.Container(height=36, content=self.game_message),
            ft.GestureDetector(content=self.arena, on_pan_update=self.drag_paddle, drag_interval=16),
            ft.Row(controls=[ScienceButton(content="←", on_click=self.game_left),
                             self.launch_button,
                             ScienceButton(content="→", on_click=self.game_right),
                             ScienceButton(content="↻", on_click=self.restart_game)]),
            ft.Text("← → / A D / 4 6：移動    Space / 5：発射・停止", size=10, color="#d6dbed"),
            ft.Text("ドラッグでも移動できます    Esc：電卓に戻る", size=10, color="#d6dbed"),
        ])

    def enter_game(self):
        self.game.reset()
        self.game_active = True
        self.content = self.build_game_view()
        self.sync_game()
        self.update()
        self.game_task = self.page.run_task(self.game_loop)

    def exit_game(self, e=None):
        self.game_active = False
        if self.game_task is not None:
            self.game_task.cancel()
            self.game_task = None
        self.secret.buffer = ""
        self.gradient = None
        self.bgcolor = "#08090d"
        self.page.bgcolor = "#15161c"
        self.content = self.calculator_view
        self.state.reset()
        self.sync_calculator()
        self.page.update()

    def will_unmount(self):
        self.game_active = False
        if self.game_task is not None:
            self.game_task.cancel()

    def sync_game(self):
        self.score_text.value = f"SCORE  {self.game.score:03d}       LIFE  {'● ' * self.game.lives}"
        messages = {
            "ready": "電卓のキーを壊せ！ Space / 5 / 発射ボタンでスタート",
            "playing": "数字の8を跳ね返して、すべてのキーを壊そう。",
            "paused": "一時停止中。Space / 5 で再開。",
            "won": "ALL CLEAR!  電卓を完全攻略！ ↻ でもう一度。",
            "over": "GAME OVER — ↻ で再挑戦できます。",
        }
        self.game_message.value = messages[self.game.status]
        for brick, control in zip(self.game.bricks, self.brick_controls):
            control.visible = brick.alive
        self.ball_control.left = self.game.ball_x - self.game.radius
        self.ball_control.top = self.game.ball_y - self.game.radius
        self.paddle_control.left = self.game.paddle_x

    @staticmethod
    def rainbow(hue, value):
        rgb = colorsys.hsv_to_rgb(hue % 1, 1.0, value)
        return "#" + "".join(f"{round(channel * 255):02x}" for channel in rgb)

    async def game_loop(self):
        previous = started = time.monotonic()
        try:
            while self.game_active:
                now = time.monotonic()
                self.game.step(now - previous)
                previous = now
                hue = (now - started) / 12
                # 彩度・明度を上げた7色の虹。高速点滅せず滑らかに循環する。
                self.gradient = ft.LinearGradient(
                    begin=ft.Alignment.TOP_LEFT, end=ft.Alignment.BOTTOM_RIGHT,
                    colors=[self.rainbow(hue + stop / 6, 1.0) for stop in range(7)])
                self.page.bgcolor = self.rainbow(hue + 0.1, 1.0)
                self.sync_game()
                self.page.update()
                await asyncio.sleep(1 / 30)
        except asyncio.CancelledError:
            raise

    def handle_game_key(self, key):
        if key in ("Escape", "AC"):
            self.exit_game()
        elif key in ("Arrow Left", "ArrowLeft", "Left", "a", "A", "4"):
            self.game_left()
        elif key in ("Arrow Right", "ArrowRight", "Right", "d", "D", "6"):
            self.game_right()
        elif key in (" ", "Space", "5", "Enter"):
            self.game_launch()

    def game_left(self, e=None):
        self.game.move_paddle(-28)
        self.sync_game()
        self.update()

    def game_right(self, e=None):
        self.game.move_paddle(28)
        self.sync_game()
        self.update()

    def game_launch(self, e=None):
        self.game.launch_or_pause()
        self.sync_game()
        self.update()

    def restart_game(self, e=None):
        self.game.reset()
        self.sync_game()
        self.update()

    def drag_paddle(self, e):
        self.game.move_paddle(e.local_delta.x)
        self.sync_game()
        self.update()


def main(page: ft.Page):
    page.title = "Apple風 科学電卓"
    page.bgcolor = "#15161c"
    page.theme_mode = ft.ThemeMode.DARK
    page.horizontal_alignment = ft.CrossAxisAlignment.CENTER
    page.padding = 16
    page.scroll = ft.ScrollMode.AUTO
    page.window.width = 470
    page.window.height = 860
    calc = CalcApp()
    page.on_keyboard_event = calc.keyboard_clicked
    page.add(calc)


if __name__ == "__main__":
    ft.run(main)
