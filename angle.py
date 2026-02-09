import time
import random
import pygame
from collections import deque
from pybooklid import read_lid_angle

# Configuration
CHECK_INTERVAL = 0.05       # How often to check angle (seconds)
MIN_SPEED_THRESHOLD = 1.0   # Degrees per second required to trigger sound
STOP_DELAY = 0.2            # Debounce time (seconds) to keep playing after motion stops
SOUND_FILE = "creaking.mp3"
SMOOTHING_WINDOW = 3        # Number of samples to average (filters high-freq noise)
JITTER_THRESHOLD = 0.3      # Minimum angle change (deg) required to register as movement

def main():
    # Initialize Audio
    try:
        pygame.mixer.init()
        pygame.mixer.music.load(SOUND_FILE)
        # Get length for random seeking
        sound_len = pygame.mixer.Sound(SOUND_FILE).get_length()
        print(f"Audio loaded. Length: {sound_len:.2f}s")
    except Exception as e:
        print(f"Error detecting audio system or file '{SOUND_FILE}': {e}")
        print("Please ensure 'creaking.mp3' is in the same folder.")
        return
# State variables
    angle_history = deque(maxlen=SMOOTHING_WINDOW)
    last_anchor_angle = None
    last_anchor_time = time.time()
    
    is_playing = False
    last_move_time = 0

    try:
        while True:
            start_time = time.time()
            raw_angle = read_lid_angle()
            now = time.time()
            
            # 1. Smooth the signal
            if raw_angle is not None:
                angle_history.append(raw_angle)
            
            # Need full window to start reliable detection
            if len(angle_history) < SMOOTHING_WINDOW:
                time.sleep(CHECK_INTERVAL)
                continue
                
            # Calculate smoothed angle
            avg_angle = sum(angle_history) / len(angle_history)
            
            # Initialize anchor if needed
            if last_anchor_angle is None:
                last_anchor_angle = avg_angle
                last_anchor_time = now
                continue

            current_speed = 0.0
            moving = False
            
            # 2. Jitter Rejection / Hysteresis
            # Only calculate speed if angle changed enough from the last "anchored" position
            diff = abs(avg_angle - last_anchor_angle)
            dt = now - last_anchor_time
            
            if diff > JITTER_THRESHOLD and dt > 0:
                # We have a significant change
                current_speed = diff / dt
                
                # Update anchor to current
                last_anchor_angle = avg_angle
                last_anchor_time = now
                
                # Check speed threshold
                if current_speed > MIN_SPEED_THRESHOLD:
                    moving = True
                    last_move_time = now
            
            # If we haven't moved enough (diff <= JITTER), we treat it as stationary
            # and DO NOT update last_anchor_angle. This lets slow accumulating movement 
            # eventually trigger the threshold, while suppressing random vibration.

            # Determine if we should be playing

            # Determine if we should be playing
            # We play if currently moving OR if we moved recently (debounce)
            should_play = moving or ((now - last_move_time) < STOP_DELAY)

            if should_play:
                if not is_playing:
                    # START PLAYING
                    # Pick a random start point, leave 20% margin at end to avoid silence
                    start_pos = 0.0
                    if sound_len > 0.5:
                        start_pos = random.uniform(0, sound_len * 0.8)
                    
                    try:
                        pygame.mixer.music.play(loops=-1, start=start_pos, fade_ms=50)
                        is_playing = True
                        print(f"Started | Speed: {current_speed:.1f} deg/s | Pos: {start_pos:.1f}s")
                    except Exception as e:
                        print(f"Playback Error: {e}")
            else:
                if is_playing:
                    # STOP PLAYING
                    pygame.mixer.music.fadeout(150)
                    is_playing = False
                    print("Stopped")

            # Sleep remaining time to maintain CHECK_INTERVAL
            elapsed = time.time() - start_time
            sleep_time = max(0, CHECK_INTERVAL - elapsed)
            time.sleep(sleep_time)

    except KeyboardInterrupt:
        print("\nExiting...")
        pygame.mixer.quit()

if __name__ == "__main__":
    main()