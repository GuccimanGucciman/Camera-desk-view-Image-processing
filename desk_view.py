import cv2
import numpy as np
import csv
import sys
import time
# Corrected import based on main.py
try:
    from pybooklid import read_lid_angle
except ImportError:
    print("Error: pybooklid not found. Defaulting to 90 degrees.")
    read_lid_angle = lambda: 90.0

# --- Configuration ---
# Use the exact same constants/logic from main.py where possible
CSV_FILE = "calibration_data.csv"
WINDOW_NAME = "Desk View"

# The calibration tool used a fixed angle of 60.0 for its calculations.
# We must use the same basis for the calibration data to be valid.
CALIBRATION_BASE_ANGLE = 60.0 

def load_calibration_data(filepath):
    """
    Loads calibration data from CSV.
    Returns: (angles, fovs, ratios) sorted by angle
    """
    angles = []
    fovs = []
    ratios = []
    
    try:
        with open(filepath, 'r') as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    a = float(row['angle'])
                    f_val = float(row['fov_scale'])
                    r_val = float(row['ratio'])
                    angles.append(a)
                    fovs.append(f_val)
                    ratios.append(r_val)
                except ValueError:
                    continue
    except FileNotFoundError:
        print(f"Error: {filepath} not found!")
        sys.exit(1)

    if not angles:
        print("Error: No valid data in CSV")
        sys.exit(1)
        
    # Sort for interpolation
    sorted_indices = np.argsort(angles)
    return (np.array(angles)[sorted_indices], 
            np.array(fovs)[sorted_indices], 
            np.array(ratios)[sorted_indices])

def get_interpolated_values(current_angle, angles, fovs, ratios):
    """
    Linearly interpolates values for the current angle.
    """
    fov = np.interp(current_angle, angles, fovs)
    ratio = np.interp(current_angle, angles, ratios)
    return fov, ratio

def compute_homography(h: int, w: int, angle_deg: float, fov_scale: float = 1.0) -> np.ndarray:
    """
    Compute Homography matching main.py logic exactly.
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

def find_camera(target_indices=[0, 1, 2]):
    for idx in target_indices:
        cap = cv2.VideoCapture(idx)
        if cap.isOpened():
            ret, _ = cap.read()
            if ret:
                return cap
            cap.release()
    return None

def main():
    # 1. Load Data
    cal_angles, cal_fovs, cal_ratios = load_calibration_data(CSV_FILE)
    print(f"Loaded calibration range: {cal_angles.min()}° - {cal_angles.max()}°")

    # 2. Setup Camera
    cap = find_camera([2, 0, 1])
    if cap is None:
        print("Cannot find working camera")
        return

    cv2.namedWindow(WINDOW_NAME, cv2.WINDOW_NORMAL)
    
    while True:
        ret, frame = cap.read()
        if not ret:
            break
            
        h, w = frame.shape[:2]
        
        # 1. Get Live Angle
        try:
            val = read_lid_angle()
            if val is not None:
                live_angle = float(val)
                # print(f"Angle: {live_angle}")
            else:
                live_angle = 90.0
                print("Warning: Sensor returned None")
        except Exception as e:
            live_angle = 90.0
            print(f"Sensor Error: {e}")
            
        # 2. Interpolate Parameters based on Live Angle
        # These are the "corrections" the user found manually.
        current_fov, current_aspect = get_interpolated_values(live_angle, cal_angles, cal_fovs, cal_ratios)
        
        # 3. Compute Transform (Using FIXED base angle as per calibration tool)
        # This effectively decouples the "view" math from the "sensor" math, 
        # relying on the calibration data to bridge them.
        H = compute_homography(h, w, CALIBRATION_BASE_ANGLE, current_fov)
        
        # 4. Crop & Warp Logic (Ported from main.py)
        ctr_src = np.array([[[w/2, h/2]]], dtype=np.float32)
        ctr_dst = cv2.perspectiveTransform(ctr_src, H)[0][0]
        
        line_src = np.array([[[0, h/2], [w, h/2]]], dtype=np.float32)
        line_dst = cv2.perspectiveTransform(line_src, H)[0]
        dist = np.linalg.norm(line_dst[1] - line_dst[0])
        
        view_width = dist * 0.6 
        base_aspect = 0.75
        view_height = view_width * base_aspect
        
        cx, cy = ctr_dst
        
        desk_rect = np.array([
            [cx - view_width/2, cy - view_height/2],
            [cx + view_width/2, cy - view_height/2],
            [cx + view_width/2, cy + view_height/2],
            [cx - view_width/2, cy + view_height/2]
        ], dtype=np.float32).reshape(-1, 1, 2)
        
        H_inv = np.linalg.inv(H)
        src_pts = cv2.perspectiveTransform(desk_rect, H_inv).reshape(4, 2)
        
        # Apply the Stretch (current_aspect) to the output window height
        out_w = 1920 # Target 1080p width
        out_h = int(out_w * base_aspect * current_aspect)
        
        dst_pts = np.float32([
            [0, 0], [out_w, 0], [out_w, out_h], [0, out_h]
        ])
        
        M = cv2.getPerspectiveTransform(src_pts, dst_pts)
        warped = cv2.warpPerspective(frame, M, (out_w, out_h))
        
        # 5. Flip (Critical for Desk View feel)
        warped = cv2.flip(warped, -1)
        
        # Optional: Add small text to show it's live
        # cv2.putText(warped, f"Lid: {live_angle:.1f}", (20, 50), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
        
        cv2.imshow(WINDOW_NAME, warped)
        
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break
            
    cap.release()
    cv2.destroyAllWindows()

if __name__ == "__main__":
    main()
