# Camera Desk View

Turn your laptop webcam into a document scanner or overhead desk camera! 

This project corrects the perspective distortion of your webcam when looking down at your desk, creating a flat "top-down" view perfect for showing documents, sketches, or hardware demonstrations.

![Desk View Example](desktop%20view.png)

## Features

- **Perspective Correction**: Transforms the angled camera view into a flat rectangle.
- **Manual Mode**: Adjustable 4-point calibration to select the desk area.
- **Auto Mode (Experimental)**: Uses the MacBook lid angle sensor to automatically calculate the correct perspective as you tilt the screen (requires `pybooklid`).
- **Setup & Presentation Modes**: Toggle between the raw view with guides and the clean final output.

## Installation

1. Create a virtual environment (optional but recommended):
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

   *Note: `pybooklid` is a custom requirement for the automatic lid angle sensor and may not be available on all systems. The application works fully in Manual Mode without it.*

## Usage

Run the main application:
```bash
python main.py
```

### Controls

| Key | Action |
| :--- | :--- |
| **TAB** | Toggle between Setup Mode (Guides) and Presentation Mode (Result) |
| **H** | Toggle Help Overlay |
| **V** | Switch Camera Input |
| **G** | Toggle Calibration Grid |
| **Q** | Quit |

#### Manual Calibration Controls
| Key | Action |
| :--- | :--- |
| **W / S** | Adjust Top Width |
| **A / D** | Adjust Bottom Width |
| **I / K** | Adjust Top Edge (Up/Down) |
| **J / L** | Adjust Bottom Edge (Up/Down) |
| **O / P** | Stretch Height (Aspect Ratio) |

#### Auto Mode Controls (If Sensor Available)
| Key | Action |
| :--- | :--- |
| **C** | Toggle Auto Mode On/Off |
| **F** | Lock/Unlock Current Angle |
| **Z / X** | Zoom In / Out |
| **I / K** | Move Viewport Near / Far |

## Extras

- `angle.py`: A fun script that plays a creaking door sound when you move your laptop lid. Run it in the background for audio feedback!

## License

MIT License
