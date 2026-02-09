"""
Calibration Data Collector

This tool is designed specifically to gather calibration data for the Desk View project.
It allows you to manually adjust the Field of View (FOV) and Aspect Ratio (Stretch)
at different lid angles to ensure a perfect top-down view.

Data is saved to 'calibration_data.csv' for later analysis/fitting.

Controls:
    [O / P] : Decrease / Increase FOV (Lens Width)
    [K / L] : Decrease / Increase Vertical Stretch (Aspect Ratio)
    [S]     : Save current calibration point
    [G]     : Toggle Grid
    [Q]     : Quit
"""

import cv2
import numpy as np
import sys
import os
import csv
from typing import Optional, Tuple, List

# --- Dependency Check ---
try:
    from pybooklid import read_lid_angle
    HAS_LID_SENSOR = True
except ImportError:
    HAS_LID_SENSOR = False
    print("WARNING: pybooklid not found. This tool requires a lid angle sensor.")

# --- Constants ---
WINDOW_NAME = "DeskView Calibration"
CALIBRATION_FILE = "calibration_data.csv"

def compute_homography(h: int, w: int, angle_deg: float, fov_scale: float = 1.0) -> np.ndarray:
    """
    Compute Homography based on Camera Logic.
    f_pixels = width * fov_scale
    """
    f = w * fov_scale
    K = np.array([
        [f, 0, w/2],
        [0, f, h/2],
        [0, 0, 1]
    ], dtype=np.float32)
    
    rad = np.radians(angle_deg) 
    c, s = np.cos(rad), np.sin(rad)
    Rx = np.array([
        [1, 0, 0],
        [0, c, -s],
        [0, s, c]
    ], dtype=np.float32)
    
    # H = K * R * K_inv
    H = K @ Rx @ np.linalg.inv(K)
    return H

def find_camera(target_indices: List[int] = [0, 1, 2]) -> Tuple[Optional[cv2.VideoCapture], int]:
    for idx in target_indices:
        cap = cv2.VideoCapture(idx)
        if cap.isOpened():
            ret, _ = cap.read()
            if ret:
                return cap, idx
            cap.release()
    return None, -1

def save_point(angle: float, fov: float, aspect: float):
    file_exists = os.path.exists(CALIBRATION_FILE)
    try:
        with open(CALIBRATION_FILE, 'a', newline='') as f:
            writer = csv.writer(f)
            if not file_exists:
                writer.writerow(["angle", "fov_scale", "aspect_ratio"])
            writer.writerow([f"{angle:.2f}", f"{fov:.3f}", f"{aspect:.3f}"])
        print(f"SAVED: Angle={angle:.1f} | FOV={fov:.3f} | Aspect={aspect:.3f}")
        return True
    except Exception as e:
        print(f"Error saving: {e}")
        return False

def draw_hud(vis: np.ndarray, angle_sensor: float, fov: float, aspect: float, msg: str, timer: int, grid: bool):
    h, w = vis.shape[:2]
    
    # Header
    cv2.putText(vis, f"SENSOR [Saved]: {angle_sensor:.1f}", (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
    # View Angle is now constant/hidden
    
    # Parameters
    y = 80
    cv2.putText(vis, f"FOV Scale [O/P]: {fov:.3f}", (20, y), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
    cv2.putText(vis, f"Stretch   [K/L]: {aspect:.3f}", (20, y+30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
    
    # Footer Instructions
    cv2.putText(vis, "[S] SAVE POINT    [Q] QUIT", (20, h - 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 1)

    # OSD Message
    if timer > 0:
        text_size = cv2.getTextSize(msg, cv2.FONT_HERSHEY_SIMPLEX, 1, 2)[0]
        cx = (w - text_size[0]) // 2
        cy = h - 60
        cv2.putText(vis, msg, (cx, cy), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0) if "Saved" in msg else (255, 255, 255), 2)

def main():
    if not HAS_LID_SENSOR:
        print("Error: This tool requires the 'pybooklid' sensor to function.")
        return

    # Init Camera
    cap, idx = find_camera([2, 0, 1])
    if cap is None:
        print("No camera found.")
        sys.exit(1)

    print(f"Calibration Tool Started on Camera {idx}")
    print("Adjust the FOV and Aspect Ratio until the image looks like a perfect top-down rectangle.")
    print("Then press [S] to save the data point.")

    # Calibration Defaults
    current_fov = 1.0
    current_aspect = 0.75 
    
    # UI Defaults
    show_grid = True # Grid highly recommended for calibration
    osd_msg = "MANUAL MODE"
    osd_timer = 30
    
    lid_angle_sensor = 0.0 # Used for Data Saving (Jittery but true)

    cv2.namedWindow(WINDOW_NAME)

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        # Read Angle (For Data Logging Only)
        try:
            raw_angle = read_lid_angle()
            if raw_angle is not None:
                lid_angle_sensor = raw_angle
        except:
            pass
            
        h, w = frame.shape[:2]
        
        # 1. Undistort
        frame_undistorted = frame 

        # 2. Compute Transform
        # CRITICAL: Using FIXED angle (e.g. 60) so only FOV/Stretch affect output
        H = compute_homography(h, w, 60.0, current_fov)
        
        # 3. Calculate Crop/Warp
        # Find pivot (Look at image center on desk plane)
        ctr_src = np.array([[[w/2, h/2]]], dtype=np.float32)
        ctr_dst = cv2.perspectiveTransform(ctr_src, H)[0][0]
        
        # Determine width of view at center
        line_src = np.array([[[0, h/2], [w, h/2]]], dtype=np.float32)
        line_dst = cv2.perspectiveTransform(line_src, H)[0]
        dist = np.linalg.norm(line_dst[1] - line_dst[0])
        
        # Arbitrary zoom logic for visibility (fixed, not user controlled here to avoid variable confusion)
        # We focus on Ratio and FOV. Zoom is just cropping.
        view_width = dist * 0.6 
        
        # We want the captured area to be conceptually "square-ish" (e.g. 4:3) on the desk
        # regardless of the stretch factor. This ensures we are stretching the PIXELS,
        # not just changing the crop window.
        base_aspect = 0.75
        view_height = view_width * base_aspect
        
        cx, cy = ctr_dst
        
        # Desk Rect
        desk_rect = np.array([
            [cx - view_width/2, cy - view_height/2],
            [cx + view_width/2, cy - view_height/2],
            [cx + view_width/2, cy + view_height/2],
            [cx - view_width/2, cy + view_height/2]
        ], dtype=np.float32).reshape(-1, 1, 2)
        
        # Back project to finding src polygon
        H_inv = np.linalg.inv(H)
        src_pts = cv2.perspectiveTransform(desk_rect, H_inv).reshape(4, 2)
        
        # Output Size: The window height adapts to the stretch factor.
        # If stretch > 1, the window gets taller for the same content -> Content stretches vertically.
        out_w = 800
        out_h = int(out_w * base_aspect * current_aspect)
        
        dst_pts = np.float32([
            [0, 0], [out_w, 0], [out_w, out_h], [0, out_h]
        ])
        
        M = cv2.getPerspectiveTransform(src_pts, dst_pts)
        warped = cv2.warpPerspective(frame_undistorted, M, (out_w, out_h))
        warped = cv2.flip(warped, -1)
        
        # 4. Grid Overlay
        if show_grid:
            color = (0, 255, 0)
            # Draw center cross
            cv2.line(warped, (out_w//2, 0), (out_w//2, out_h), (0, 100, 255), 1)
            cv2.line(warped, (0, out_h//2), (out_w, out_h//2), (0, 100, 255), 1)
            # Regular Grid
            step = 50
            for x in range(0, out_w, step):
                cv2.line(warped, (x, 0), (x, out_h), color, 1)
            for y in range(0, out_h, step):
                cv2.line(warped, (0, y), (out_w, y), color, 1)

        # 5. UI
        if osd_timer > 0: osd_timer -= 1
        draw_hud(warped, lid_angle_sensor, current_fov, current_aspect, osd_msg, osd_timer, show_grid)
        
        cv2.imshow(WINDOW_NAME, warped)
        
        # 6. Controls
        key = cv2.waitKey(1) & 0xFF
        if key == ord('q'): return
        
        step_fov = 0.005
        step_asp = 0.005
        
        if key == ord('o'): current_fov -= step_fov
        elif key == ord('p'): current_fov += step_fov
        elif key == ord('k'): current_aspect -= step_asp
        elif key == ord('l'): current_aspect += step_asp
        elif key == ord('g'): show_grid = not show_grid
        elif key == ord('s'): 
            # SAVE THE SENSOR ANGLE
            if save_point(lid_angle_sensor, current_fov, current_aspect):
                osd_msg = "Angle Saved!"
                osd_timer = 60 # 2 sec
                
    cap.release()
    cv2.destroyAllWindows()

if __name__ == "__main__":
    main()
