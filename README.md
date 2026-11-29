# Universal Tower Defence Macro

A generic, config-driven macro for any game or app. Steps are defined in `config.json`;
no game-specific code.

## Setup
    pip install -r requirements.txt
    python app.py            # or: python app.py path\to\other-config.json

## Config
- `hotkeys.start` / `hotkeys.stop` — global keys (default F4 / F5).
- `active_profile` — which profile in `profiles` to run.
- `loops` — how many times to run the profile (`0` = until stopped).
- `loop_delay` — seconds between loops.
- `profiles` — named lists of steps.

Step types: `click`, `key`, `hotkey`, `text`, `wait`, `image` (finds a screenshot in
`templates/` and clicks it; `if_missing` is `skip`, `stop` or `fail`).
The header of `engine.py` documents every field.

## Safety
Move the mouse to the top-left corner of the screen to abort (pyautogui failsafe).

## Extending
Add a new step type: add its name to `STEP_TYPES`, validate it in `validate_step`,
and handle it in `Macro._run_step`.
