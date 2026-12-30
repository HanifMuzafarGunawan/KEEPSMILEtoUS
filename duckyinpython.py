# License : GPLv2.0
# copyright (c) 2023  Dave Bailey
# Author: Dave Bailey (dbisu, @daveisu)
#
#  TODO: ADD support for the following:
# Add jitter
# Add LED functionality
import re
import time
import random
import digitalio
from digitalio import DigitalInOut, Pull
from adafruit_debouncer import Debouncer
import board
from board import *
import asyncio
import usb_hid
from adafruit_hid.keyboard import Keyboard
from adafruit_hid.consumer_control import ConsumerControl
from adafruit_hid.consumer_control_code import ConsumerControlCode
from pins import *

# US layout (laptop uji memakai layout US).
from adafruit_hid.keyboard_layout_us import KeyboardLayoutUS as KeyboardLayout
from adafruit_hid.keycode import Keycode

def _capsOn():
    return kbd.led_on(Keyboard.LED_CAPS_LOCK)

def _numOn():
    return kbd.led_on(Keyboard.LED_NUM_LOCK)

def _scrollOn():
    return kbd.led_on(Keyboard.LED_SCROLL_LOCK)

def pressLock(key):
    kbd.press(key)
    kbd.release(key)

# Onboard LED abstraction. Code.py registers the board LED here so that
# DuckyScript LED commands work on both Pico (PWMOut) and Pico W (DigitalInOut).
_ledDevice = None

def setLed(led):
    global _ledDevice
    _ledDevice = led

def _ledIsOn():
    if _ledDevice is None:
        return False
    if hasattr(_ledDevice, "duty_cycle"):
        return _ledDevice.duty_cycle > 0
    return bool(_ledDevice.value)

def _setLed(on):
    if _ledDevice is None:
        return
    if hasattr(_ledDevice, "duty_cycle"):
        _ledDevice.duty_cycle = 65535 if on else 0
    else:
        _ledDevice.value = 1 if on else 0

def SaveKeyboardLedState():
    variables["$_INITIAL_SCROLLLOCK"] = _scrollOn()
    variables["$_INITIAL_NUMLOCK"] = _numOn()
    variables   ["$_INITIAL_CAPSLOCK"] = _capsOn()


def RestoreKeyboardLedState():
    if(variables["$_INITIAL_CAPSLOCK"] != _capsOn()):
        pressLock(Keycode.CAPS_LOCK)
    if(variables["$_INITIAL_NUMLOCK"] != _numOn()):
        pressLock(Keycode.NUM_LOCK)
    if(variables["$_INITIAL_SCROLLLOCK"] != _scrollOn()):
        pressLock(Keycode.SCROLL_LOCK)

duckyKeys = {
    'WINDOWS': Keycode.GUI, 'RWINDOWS': Keycode.RIGHT_GUI, 'GUI': Keycode.GUI, 'RGUI': Keycode.RIGHT_GUI, 'COMMAND': Keycode.GUI, 'RCOMMAND': Keycode.RIGHT_GUI,
    'APP': Keycode.APPLICATION, 'MENU': Keycode.APPLICATION, 'SHIFT': Keycode.SHIFT, 'RSHIFT': Keycode.RIGHT_SHIFT,
    'ALT': Keycode.ALT, 'RALT': Keycode.RIGHT_ALT, 'OPTION': Keycode.ALT, 'ROPTION': Keycode.RIGHT_ALT, 'CONTROL': Keycode.CONTROL, 'CTRL': Keycode.CONTROL, 'RCTRL': Keycode.RIGHT_CONTROL,
    'DOWNARROW': Keycode.DOWN_ARROW, 'DOWN': Keycode.DOWN_ARROW, 'LEFTARROW': Keycode.LEFT_ARROW,
    'LEFT': Keycode.LEFT_ARROW, 'RIGHTARROW': Keycode.RIGHT_ARROW, 'RIGHT': Keycode.RIGHT_ARROW,
    'UPARROW': Keycode.UP_ARROW, 'UP': Keycode.UP_ARROW, 'BREAK': Keycode.PAUSE,
    'PAUSE': Keycode.PAUSE, 'CAPSLOCK': Keycode.CAPS_LOCK, 'DELETE': Keycode.DELETE,
    'END': Keycode.END, 'ESC': Keycode.ESCAPE, 'ESCAPE': Keycode.ESCAPE, 'HOME': Keycode.HOME,
    'INSERT': Keycode.INSERT, 'NUMLOCK': Keycode.KEYPAD_NUMLOCK, 'PAGEUP': Keycode.PAGE_UP,
    'PAGEDOWN': Keycode.PAGE_DOWN, 'PRINTSCREEN': Keycode.PRINT_SCREEN, 'ENTER': Keycode.ENTER,
    'SCROLLLOCK': Keycode.SCROLL_LOCK, 'SPACE': Keycode.SPACE, 'TAB': Keycode.TAB,
    'BACKSPACE': Keycode.BACKSPACE,
    'A': Keycode.A, 'B': Keycode.B, 'C': Keycode.C, 'D': Keycode.D, 'E': Keycode.E,
    'F': Keycode.F, 'G': Keycode.G, 'H': Keycode.H, 'I': Keycode.I, 'J': Keycode.J,
    'K': Keycode.K, 'L': Keycode.L, 'M': Keycode.M, 'N': Keycode.N, 'O': Keycode.O,
    'P': Keycode.P, 'Q': Keycode.Q, 'R': Keycode.R, 'S': Keycode.S, 'T': Keycode.T,
    'U': Keycode.U, 'V': Keycode.V, 'W': Keycode.W, 'X': Keycode.X, 'Y': Keycode.Y,
    'Z': Keycode.Z, 'F1': Keycode.F1, 'F2': Keycode.F2, 'F3': Keycode.F3,
    'F4': Keycode.F4, 'F5': Keycode.F5, 'F6': Keycode.F6, 'F7': Keycode.F7,
    'F8': Keycode.F8, 'F9': Keycode.F9, 'F10': Keycode.F10, 'F11': Keycode.F11,
    'F12': Keycode.F12, 'F13': Keycode.F13, 'F14': Keycode.F14, 'F15': Keycode.F15,
    'F16': Keycode.F16, 'F17': Keycode.F17, 'F18': Keycode.F18, 'F19': Keycode.F19,
    'F20': Keycode.F20, 'F21': Keycode.F21, 'F22': Keycode.F22, 'F23': Keycode.F23,
    'F24': Keycode.F24
}
duckyConsumerKeys = {
    'MK_VOLUP': ConsumerControlCode.VOLUME_INCREMENT, 'MK_VOLDOWN': ConsumerControlCode.VOLUME_DECREMENT, 'MK_MUTE': ConsumerControlCode.MUTE,
    'MK_NEXT': ConsumerControlCode.SCAN_NEXT_TRACK, 'MK_PREV': ConsumerControlCode.SCAN_PREVIOUS_TRACK,
    'MK_PP': ConsumerControlCode.PLAY_PAUSE, 'MK_STOP': ConsumerControlCode.STOP
}

variables = {"$_RANDOM_MIN": 0, "$_RANDOM_MAX": 65535,"$_EXFIL_MODE_ENABLED": False,"$_EXFIL_LEDS_ENABLED": False,"$_INITIAL_SCROLLLOCK": False, "$_INITIAL_NUMLOCK": False, "$_INITIAL_CAPSLOCK": False, "$_EXFIL_SAVE_FILE": False}
internalVariables = {"$_CAPSLOCK_ON": _capsOn, "$_NUMLOCK_ON": _numOn, "$_SCROLLLOCK_ON": _scrollOn}
defines = {}
functions = {}

letters = "abcdefghijklmnopqrstuvwxyz"
numbers = "0123456789"
specialChars = "!@#$%^&*()"

class IF:
    def __init__(self, condition, codeIter):
        self.condition = condition
        # Keep the original line iterator so the outer runScript() loop
        # continues correctly after END_IF.
        self.codeIter = iter(codeIter)
        self.lastIfResult = None

    def _nextLine(self):
        try:
            return next(self.codeIter)
        except StopIteration:
            return None

    def _skipBlock(self, kind):
        """Skip a nested IF block and its matching END_IF."""
        depth = 1
        while True:
            raw = self._nextLine()
            if raw is None:
                break
            line = raw.strip().upper()
            if line.startswith("END_" + kind):
                depth -= 1
            elif line.startswith(kind):
                depth += 1
            if depth == 0:
                break
        return self.codeIter

    def _exitIf(self):
        """Skip the remaining ELSE branch up to the matching END_IF."""
        depth = 0
        while True:
            raw = self._nextLine()
            if raw is None:
                break
            line = raw.strip().upper()
            if line.startswith("END_IF"):
                depth -= 1
                if depth < 0:
                    break
            elif line.startswith("IF"):
                depth += 1
        return self.codeIter

    async def runIf(self):
        if isinstance(self.condition, str):
            self.lastIfResult = evaluateExpression(self.condition)
        elif isinstance(self.condition, bool):
            self.lastIfResult = self.condition
        else:
            raise ValueError("Invalid condition type")

        while True:
            raw = self._nextLine()
            if raw is None:
                break
            line = raw.strip()
            if line == "":
                continue

            upper = line.upper()

            if upper.startswith("IF"):
                # Nested IF: execute only when this branch is active,
                # otherwise skip its whole block.
                if self.lastIfResult:
                    self.codeIter, _ = await IF(_getIfCondition(line), self.codeIter).runIf()
                else:
                    self._skipBlock("IF")
                continue

            if upper.startswith("END_IF"):
                return (self.codeIter, self.lastIfResult)

            if upper.startswith("ELSE"):
                if self.lastIfResult:
                    self._exitIf()
                    return (self.codeIter, True)

                rest = line[4:].strip()
                if rest.upper().startswith("IF"):
                    # ELSE IF chain
                    self.codeIter, result = await IF(_getIfCondition(rest), self.codeIter).runIf()
                    return (self.codeIter, True if result in (True, -1) else result)
                # Regular ELSE block
                self.codeIter, _ = await IF(True, self.codeIter).runIf()
                return (self.codeIter, True)

            if self.lastIfResult:
                self.codeIter = await parseLine(line, self.codeIter)

        return (self.codeIter, self.lastIfResult)

def _getIfCondition(line):
    return str(line).strip()[2:].strip()

def _isCodeBlock(line):
    line = line.upper().strip()
    if line.startswith("IF") or line.startswith("WHILE"):
        return True
    return False

def _getCodeBlock(linesIter):
    """Returns the code block starting at the given line."""
    code = []
    depth = 1
    for line in linesIter:
        line = line.strip()
        if line.upper().startswith("END_"):
            depth -= 1
        elif _isCodeBlock(line):
            depth += 1
        if depth <= 0:
            break
        code.append(line)
    return code

def evaluateExpression(expression):
    """Evaluates an expression with variables and returns the result."""
    # Replace variables (e.g., $FOO) in the expression with their values
    expression = re.sub(r"\$(\w+)", lambda m: str(variables.get(f"${m.group(1)}", 0)), expression)

    expression = expression.replace("^", "**")     #< Replace ^ with ** for exponentiation
    expression = expression.replace("&&", "and")
    expression = expression.replace("||", "or")

    expression = expression.replace("TRUE", "True")
    expression = expression.replace("FALSE", "False")

    return eval(expression, {}, variables)

def _stripQuotes(text):
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "'\"":
        return text[1:-1]
    return text

def evaluateValue(expression):
    """Evaluate a numeric/bool expression, otherwise keep it as literal text.

    This lets a payload use a Windows path directly:
        VAR $SRC = C:\\Users\\Public\\test.txt
    without Python trying to interpret backslash escapes.
    """
    text = expression.strip()

    # Windows drive/UNC path, or any value with a backslash: keep it literal.
    if re.match(r"^[A-Za-z]:[\\/]", text) or "\\" in text:
        return _stripQuotes(text)

    try:
        return evaluateExpression(text)
    except (SyntaxError, NameError, TypeError):
        return _stripQuotes(text)

def deepcopy(List):
    return(List[:])

def convertLine(line):
    commands = []
    # print(line)
    # loop on each key - the filter removes empty values
    for key in filter(None, line.split(" ")):
        key = key.upper()
        # find the keycode for the command in the list
        command_keycode = duckyKeys.get(key, None)
        command_consumer_keycode = duckyConsumerKeys.get(key, None)
        if command_keycode is not None:
            # if it exists in the list, use it
            commands.append(command_keycode)
        elif command_consumer_keycode is not None:
            # if it exists in the list, use it
            commands.append(1000+command_consumer_keycode)
        elif hasattr(Keycode, key):
            # if it's in the Keycode module, use it (allows any valid keycode)
            commands.append(getattr(Keycode, key))
        else:
            # if it's not a known key name, show the error for diagnosis
            print(f"Unknown key: <{key}>")
    # print(commands)
    return commands

def runScriptLine(line):
    keys = convertLine(line)
    for k in keys:
        if k > 1000:
            consumerControl.press(int(k-1000))
        else:
            kbd.press(k)
    for k in reversed(keys):
        if k > 1000:
            consumerControl.release()
        else:
            kbd.release(k)

def sendString(line):
    layout.write(line)

def replaceVariables(line):
    for var in variables:
        line = line.replace(var, str(variables[var]))
    for var in internalVariables:
        line = line.replace(var, str(internalVariables[var]()))
    return line

def replaceDefines(line):
    for define, value in defines.items():
        line = line.replace(define, value)
    return line

async def parseLine(line, script_lines):
    global defaultDelay, variables, functions, defines
    line = line.strip()
    line = line.replace("$_RANDOM_INT", str(random.randint(int(variables.get("$_RANDOM_MIN", 0)), int(variables.get("$_RANDOM_MAX", 65535)))))
    line = replaceDefines(line)
    if line[:10] == "INJECT_MOD":
        line = line[11:]
    elif line.startswith("REM_BLOCK"):
        while line.startswith("END_REM") == False:
            line = next(script_lines).strip()
            # print(line)
    elif(line[0:3] == "REM"):
        pass
    elif line.startswith("HOLD"):
        # HOLD command to press and hold a key
        key = line[5:].strip().upper()
        commandKeycode = duckyKeys.get(key, None)
        if commandKeycode:
            kbd.press(commandKeycode)

        else:
            print(f"Unknown key to HOLD: <{key}>")
    elif line.startswith("RELEASE"):
        # RELEASE command to release a held key
        key = line[8:].strip().upper()
        commandKeycode = duckyKeys.get(key, None)
        if commandKeycode:
            kbd.release(commandKeycode)
        else:
            print(f"Unknown key to RELEASE: <{key}>")
    elif(line[0:5] == "DELAY"):
        line = replaceVariables(line)
        time.sleep(float(line[6:])/1000)
    elif line == "STRINGLN":               #< stringLN block
        line = next(script_lines).strip()
        line = replaceVariables(line)
        while line.startswith("END_STRINGLN") == False:
            sendString(line)
            kbd.press(Keycode.ENTER)
            kbd.release(Keycode.ENTER)
            line = next(script_lines).strip()
            line = replaceVariables(line)
            line = replaceDefines(line)
    elif(line[0:8] == "STRINGLN"):
        sendString(replaceVariables(line[9:]))
        kbd.press(Keycode.ENTER)
        kbd.release(Keycode.ENTER)
    elif line == "STRING":                 #< string block
        line = next(script_lines).strip()
        line = replaceVariables(line)
        while line.startswith("END_STRING") == False:
            sendString(line)
            line = next(script_lines).strip()
            line = replaceVariables(line)
            line = replaceDefines(line)
    elif(line[0:6] == "STRING"):
        sendString(replaceVariables(line[7:]))
    elif(line[0:5] == "PRINT"):
        line = replaceVariables(line[6:])
        print("[SCRIPT]: " + line)
    elif(line[0:6] == "IMPORT"):
        await runScript(line[7:])
    elif(line[0:13] == "DEFAULT_DELAY"):
        defaultDelay = int(line[14:]) * 10
    elif(line[0:12] == "DEFAULTDELAY"):
        defaultDelay = int(line[13:]) * 10
    elif line.startswith("LED_OFF"):
        _setLed(False)
    elif line.startswith("LED_ON"):
        _setLed(True)
    elif line.startswith("LED_R") or line.startswith("LED_G"):
        _setLed(True)
    elif line.startswith("LED"):
        # Plain "LED" (or unknown LED_* variant): toggle current state
        _setLed(not _ledIsOn())
    elif(line[0:21] == "WAIT_FOR_BUTTON_PRESS"):
        button_pressed = False
        # NOTE: we don't use assincio in this case because we want to block code execution
        while not button_pressed:
            button1.update()

            button1Pushed = button1.fell
            button1Released = button1.rose
            button1Held = not button1.value

            if(button1Pushed):
                print("Button 1 pushed")
                button_pressed = True
    elif line.startswith("VAR"):
        match = re.match(r"VAR\s+\$(\w+)\s*=\s*(.+)", line)
        if match:
            varName = f"${match.group(1)}"
            value = evaluateValue(match.group(2))
            variables[varName] = value
        else:
            raise SyntaxError(f"Invalid variable declaration: {line}")
    elif line.startswith("$"):
        match = re.match(r"\$(\w+)\s*=\s*(.+)", line)
        if match:
            varName = f"${match.group(1)}"
            expression = match.group(2)
            value = evaluateValue(expression)
            variables[varName] = value
        else:
            raise SyntaxError(f"Invalid variable update, declare variable first: {line}")
    elif line.startswith("DEFINE"):
        defineLocation = line.find(" ")
        valueLocation = line.find(" ", defineLocation + 1)
        defineName = line[defineLocation+1:valueLocation]
        defineValue = line[valueLocation+1:]
        defines[defineName] = defineValue
    elif line.startswith("FUNCTION"):
        # print("ENTER FUNCTION")
        func_name = line.split()[1]
        functions[func_name] = []
        line = next(script_lines).strip()
        while line != "END_FUNCTION":
            functions[func_name].append(line)
            line = next(script_lines).strip()
    elif line.startswith("WHILE"):
        # print("ENTER WHILE LOOP")
        condition = line[5:].strip()
        loopCode = list(_getCodeBlock(script_lines))
        while evaluateExpression(condition) == True:
            currentIterCode = deepcopy(loopCode)
            print(loopCode)
            while currentIterCode:
                loopLine = currentIterCode.pop(0)
                currentIterCode = list(await parseLine(loopLine, iter(currentIterCode)))      #< very inefficient, should be replaced later.

    elif line.upper().startswith("IF"):
        # print("ENTER IF")
        script_lines, ret = await IF(_getIfCondition(line), script_lines).runIf()
        print(f"IF returned {ret} code")
    elif line.upper().startswith("END_IF"):
        pass
    elif line == "RANDOM_LOWERCASE_LETTER":
        sendString(random.choice(letters))
    elif line == "RANDOM_UPPERCASE_LETTER":
        sendString(random.choice(letters.upper()))
    elif line == "RANDOM_LETTER":
        sendString(random.choice(letters + letters.upper()))
    elif line == "RANDOM_NUMBER":
        sendString(random.choice(numbers))
    elif line == "RANDOM_SPECIAL":
        sendString(random.choice(specialChars))
    elif line == "RANDOM_CHAR":
        sendString(random.choice(letters + letters.upper() + numbers + specialChars))
    elif line == "VID_RANDOM" or line == "PID_RANDOM":
        for _ in range(4):
            sendString(random.choice("0123456789ABCDEF"))
    elif line == "MAN_RANDOM" or line == "PROD_RANDOM":
        for _ in range(12):
            sendString(random.choice(letters + letters.upper() + numbers))
    elif line == "SERIAL_RANDOM":
        for _ in range(12):
            sendString(random.choice(letters + letters.upper() + numbers + specialChars))
    elif line == "RESET":
        kbd.release_all()
    elif line == "SAVE_HOST_KEYBOARD_LOCK_STATE":
        SaveKeyboardLedState()
    elif line == "RESTORE_HOST_KEYBOARD_LOCK_STATE":
        RestoreKeyboardLedState()
    elif line == "WAIT_FOR_SCROLL_CHANGE":
        last_scroll_state = _scrollOn()
        while True: 
            current_scroll_state = _scrollOn()
            if current_scroll_state != last_scroll_state:
                break
            await asyncio.sleep(0.01)
    elif line in functions:
        # Execute the function body with a shared iterator so blocks
        # (STRING/IF/WHILE) inside a function work correctly.
        func_iter = iter(list(functions[line]))
        while True:
            try:
                func_line = next(func_iter)
            except StopIteration:
                break
            func_line = func_line.strip()
            if func_line == "":
                continue
            func_iter = await parseLine(func_line, func_iter)
    else:
        runScriptLine(line)
    
    return(script_lines)

kbd = Keyboard(usb_hid.devices)
consumerControl = ConsumerControl(usb_hid.devices)
layout = KeyboardLayout(kbd)



def getProgrammingStatus():
    # see setup mode for instructions
    progStatus = not progStatusPin.value
    return(progStatus)


defaultDelay = 0

# LED indicator state: True while a payload script is being executed
payloadRunning = False

# Setup mode indicator: True while GP0 programming mode is active
programmingMode = False

async def runScript(file):
    global defaultDelay, payloadRunning, programmingMode
    # Cegah dua payload berjalan bersamaan (mis. auto-run saat boot lalu
    # tombol GP22 ditekan). Ketikan yang tumpang-tindih bisa membuka
    # jendela/file acak di host.
    if payloadRunning:
        print("pico-vault: payload masih berjalan, abaikan", file)
        return
    payloadRunning = True
    programmingMode = False

    duckyScriptPath = file
    restart = True
    try:
        while restart:
            restart = False
            with open(duckyScriptPath, "r", encoding='utf-8') as f:
                script_lines = iter(f.readlines())
                previousLine = ""
                for line in script_lines:
                    # Tolerate a UTF-8 BOM if the file was saved by Notepad.
                    line = line.lstrip("\ufeff")
                    print(f"runScript: {line}")
                    if(line[0:6] == "REPEAT"):
                        for i in range(int(line[7:])):
                            #repeat the last command
                            await parseLine(previousLine, script_lines)
                            time.sleep(float(defaultDelay) / 1000)
                    elif line.startswith("RESTART_PAYLOAD"):
                        restart = True
                        break
                    elif line.startswith("STOP_PAYLOAD"):
                        restart = False
                        break
                    else:
                        await parseLine(line, script_lines)
                        previousLine = line
                    time.sleep(float(defaultDelay) / 1000)
    except OSError as e:
        print("Unable to open file", file)
    finally:
        payloadRunning = False

def selectPayload():
    global payload1Pin
    payload = "payload.dd"

    if(not payload1Pin.value):
        # GP4 -> GND: unlock (decrypt) the vault
        payload = "vault_unlock.dd"
    else:
        # no jumper: lock (encrypt) the vault
        payload = "payload.dd"

    return payload

async def blink_led(led):
    print("Blink")
    if(board.board_id == 'raspberry_pi_pico' or board.board_id == 'raspberry_pi_pico2'):
        blink_pico_led(led)
    elif(board.board_id == 'raspberry_pi_pico_w' or board.board_id == 'raspberry_pi_pico2_w'):
        blink_pico_w_led(led)


async def blink_pico_led(led):
    print("starting blink_pico_led")
    while True:
        if(variables.get("$_EXFIL_LEDS_ENABLED")):
            # exfil mode: solid on
            led.duty_cycle = 65535
        elif programmingMode:
            # setup mode: double blink, then pause
            led.duty_cycle = 65535
            await asyncio.sleep(0.08)
            led.duty_cycle = 0
            await asyncio.sleep(0.08)
            led.duty_cycle = 65535
            await asyncio.sleep(0.08)
            led.duty_cycle = 0
            await asyncio.sleep(0.08)
            await asyncio.sleep(0.76)
        elif payloadRunning:
            # payload running: three quick blinks, then pause
            for _ in range(3):
                led.duty_cycle = 65535
                await asyncio.sleep(0.08)
                led.duty_cycle = 0
                await asyncio.sleep(0.08)
            await asyncio.sleep(0.6)
        else:
            # idle: gentle breathing (smooth full fade)
            for i in range(0, 101, 4):
                led.duty_cycle = int(i * 65535 / 100)
                await asyncio.sleep(0.025)
            for i in range(100, -1, -4):
                led.duty_cycle = int(i * 65535 / 100)
                await asyncio.sleep(0.025)


async def blink_pico_w_led(led):
    print("starting blink_pico_w_led")
    while True:
        if(variables.get("$_EXFIL_LEDS_ENABLED")):
            # exfil mode: solid on
            led.value = 1
        elif programmingMode:
            # setup mode: double blink, then pause
            led.value = 1
            await asyncio.sleep(0.08)
            led.value = 0
            await asyncio.sleep(0.08)
            led.value = 1
            await asyncio.sleep(0.08)
            led.value = 0
            await asyncio.sleep(0.08)
            await asyncio.sleep(0.76)
        elif payloadRunning:
            # payload running: three quick blinks, then pause
            for _ in range(3):
                led.value = 1
                await asyncio.sleep(0.08)
                led.value = 0
                await asyncio.sleep(0.08)
            await asyncio.sleep(0.6)
        else:
            # idle: slow steady blink
            led.value = 1
            await asyncio.sleep(0.8)
            led.value = 0
            await asyncio.sleep(0.8)


async def monitor_buttons(button1):
    global inBlinkeyMode, inMenu, enableRandomBeep, enableSirenMode,pixel
    print("starting monitor_buttons")
    button1Down = False
    while True:
        button1.update()

        button1Pushed = button1.fell
        button1Released = button1.rose
        button1Held = not button1.value

        if(button1Pushed):
            print("Button 1 pushed")
            button1Down = True
        if(button1Released):
            print("Button 1 released")
            if(button1Down):
                print("push and released")

        if(button1Released):
            if(button1Down):
                # Run selected payload
                payload = selectPayload()
                print("Running ", payload)
                await runScript(payload)
                print("Done")
            button1Down = False

        await asyncio.sleep(0)

class _MemLoot:
    """In-memory write-only buffer (no file created on the Pico).
    Used by default for exfil; set $_EXFIL_SAVE_FILE = TRUE in the
    payload to persist to loot.txt instead."""
    def __init__(self):
        self.data = bytearray()

    def write(self, b):
        self.data += b

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


async def monitor_led_changes():
    print("starting monitor_led_changes")

    while True:
        if variables.get("$_EXFIL_MODE_ENABLED"):
            try:
                bit_list = []
                last_caps_state = _capsOn()
                last_num_state = _numOn()
                last_scroll_state = _scrollOn()

                # Default: in-memory buffer (no file created).
                # Set $_EXFIL_SAVE_FILE = TRUE in payload to persist to loot.txt.
                if variables.get("$_EXFIL_SAVE_FILE"):
                    loot_dest = open("loot.txt", "ab")
                else:
                    loot_dest = _MemLoot()
                with loot_dest as file:
                    while variables.get("$_EXFIL_MODE_ENABLED"):
                        caps_state = _capsOn()
                        num_state = _numOn()
                        scroll_state = _scrollOn()

                        if caps_state != last_caps_state:
                            bit_list.append(0)
                            last_caps_state = caps_state 

                        elif num_state != last_num_state:
                            bit_list.append(1)
                            last_num_state = num_state

                        if len(bit_list) == 8:
                            byte = 0
                            for b in bit_list:
                                byte = (byte << 1) | b
                            file.write(bytes([byte]))
                            bit_list = []

                        if scroll_state != last_scroll_state:
                            variables["$_EXFIL_LEDS_ENABLED"] = False
                            break            
                        
                        await asyncio.sleep(0.001)
            except Exception as e:
                print(f"Error occurred: {e}")

        await asyncio.sleep(0.0)

