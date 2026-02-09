"""
Creaking Angle Sound Effect

This script plays a sound effect when the laptop lid angle changes, 
simulating a "creaking door" effect.

Requirements:
- pybooklid (Lid sensor)
- pygame (Audio playback)
- 'creaking.mp3' file in the same directory.
"""

import time
import random
import sys
from collections import deque
from typing import Optional

# Configuration
CHECK_INTERVAL_SEC = 0.001
MIN_SPEED_THRESHOLD = 1.0   # Deg/s
STOP_DELAY_SEC = 0
SOUND_FILE = "creaking.mp3"
SMOOTHING_WINDOW = 3
JITTER_THRESHOLD = 1

# Dependencies
try:
    import pygame
except ImportError:
    print("Error: 'pygame' module not found. Install it via: pip install pygame")
    sys.exit(1)

try:
    from pybooklid import read_lid_angle
    HAS_LID_SENSOR = True
except ImportError:
    print("Warning: 'pybooklid' module not found. Lid sensor data unavailable.")
    HAS_LID_SENSOR = False


def main():
    if not HAS_LID_SENSOR:
        print("Exiting because no lid sensor is available.")
        return

    # Initialize Audio
    try:
        pygame.mixer.init()
        pygame.mixer.music.load(SOUND_FILE)
        sound_len = pygame.mixer.Sound(SOUND_FILE).get_length()
        print(f"Audio loaded '{SOUND_FILE}'. Length: {sound_len:.2f}s")
    except Exception as e:
        print(f"Error loading audio '{SOUND_FILE}': {e}")
        return

    # State
    angle_history = deque(maxlen=SMOOTHING_WINDOW)
    last_anchor_angle: Optional[float] = None
    last_anchor_time = time.time()
    
    is_playing = False
    last_move_time = 0.0

    print("Listening for lid movement... (Press Ctrl+C to stop)")

    try:
        while True:
            start_time = time.time()
            
            # Read Sensor
            try:
                raw_angle = read_lid_angle()
            except Exception:
                raw_angle = None
                
            now = time.time()
            
            if raw_angle is not None:
                angle_history.append(raw_angle)
            
            # Wait for buffer
            if len(angle_history) < SMOOTHING_WINDOW:
                time.sleep(CHECK_INTERVAL_SEC)
                continue
                
            avg_angle = sum(angle_history) / len(angle_history)
            
            # Initialize Anchor
            if last_anchor_angle is None:
                last_anchor_angle = avg_angle
                last_anchor_time = now
                continue

            # Motion Detection
            moving = False
            current_speed = 0.0
            
            diff = abs(avg_angle - last_anchor_angle)
            dt = now - last_anchor_time
            
            if diff > JITTER_THRESHOLD and dt > 0:
                current_speed = diff / dt
                last_anchor_angle = avg_angle
                last_anchor_time = now
                
                if current_speed > MIN_SPEED_THRESHOLD:
                    moving = True
                    last_move_time = now
            
            # Playback Control
            should_play = moving or ((now - last_move_time) < STOP_DELAY_SEC)

            if should_play:
                if not is_playing:
                    # Start random playback
                    start_pos = 0.0
                    if sound_len > 0.5:
                        start_pos = random.uniform(0, sound_len * 0.8)
                    
                    try:
                        pygame.mixer.music.play(loops=-1, start=start_pos, fade_ms=50)
                        is_playing = True
                        print(f"Motion! Speed: {current_speed:.1f} d/s")
                    except Exception as e:
                        print(f"Playback Error: {e}")
            else:
                if is_playing:
                    pygame.mixer.music.fadeout(150)
                    is_playing = False

            # Loop Timing
            elapsed = time.time() - start_time
            sleep_time = max(0, CHECK_INTERVAL_SEC - elapsed)
            time.sleep(sleep_time)

    except KeyboardInterrupt:
        print("\nExiting...")
        pygame.mixer.quit()

if __name__ == "__main__":
    main()
