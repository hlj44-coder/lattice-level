# Lattice Level

A two-player game about Cooper pairs. You and your partner are two electrons
moving through a lattice of positive ions. Each electron pulls nearby ions
towards it, leaving a trail of extra positive charge behind it, and that
trail pulls on the other electron. One electron can lead the other around
through this slipstream.

## Setup

Needs Python 3.

```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Play

```
python main.py
```

| Key | Action |
|---|---|
| WASD | Player 1 (blue electron) |
| Arrow keys | Player 2 (green electron) |
| Tab | Show/hide physics info |
| R | Reset positions |
| Esc | Quit |

The panel on the right has sliders for every physics constant, so you can
change them while playing. **Save** writes your values to `tuning.json`,
which is loaded the next time the game starts.
