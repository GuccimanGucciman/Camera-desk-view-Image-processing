import cv2
import numpy as np
try:
    from pybooklid import read_lid_angle
    HAS_LID_SENSOR = True
except ImportError:
    HAS_LID_SENSOR = False

def compute_homography(h, w, angle_deg, fov_scale=1.0):
    """
    Compute the Homography matrix H that warps the camera view to a top-down view
    based on the lid angle.
    """
    # Intrinsic Matrix (Approximate)
    # f = width (approx 53 deg H-FOV) -> Adjusted by fov_scale
    f = w * fov_scale
    K = np.array([
        [f, 0, w/2],
        [0, f, h/2],
        [0, 0, 1]
    ], dtype=np.float32)
    
    # Angle is 0=Lid Closed (Cam down), 90=Lid Vertical (Cam Front)
    # Pitch relative to "Down" is just 'angle' degrees
    # If angle is 0, we are looking straight down (no rotation needed relative to down)
    
    # Try inverting the rotation logic based on user feedback
    # If the trapezoid is "upside down" (wide at top), we are correcting in the wrong direction
    
    rad = np.radians(angle_deg) 
    
    # Rotation around X-axis
    c, s = np.cos(rad), np.sin(rad)
    Rx = np.array([
        [1, 0, 0],
        [0, c, -s],
        [0, s, c]
    ], dtype=np.float32)
    
    # Homography H = K * R * K_inv
    # This H maps PIXELS -> RECTIFIED PIXELS
    H = K @ Rx @ np.linalg.inv(K)
    return H

def get_calibrated_warped_view(frame, angle_deg, fov_scale=1.0):
    """
    Legacy wrapper for full-frame warping (unused in new logic but kept for reference if needed)
    """
    h, w = frame.shape[:2]
    H = compute_homography(h, w, angle_deg, fov_scale)
    
    # We need to determine the output size and translation...
    # (Simplified for brevity as we are moving to ROI logic)
    # ...
    # For now, let's just return the ROI logic in main
    return frame # Placeholder

def main():
    # Initialize the camera
    cap = None
    target_indices = [2, 0, 1]
    current_camera_index = 0
    
    # Try initial connection
    for idx in target_indices:
        temp_cap = cv2.VideoCapture(idx)
        if temp_cap.isOpened():
            ret, _ = temp_cap.read()
            if ret:
                cap = temp_cap
                current_camera_index = idx
                break
            else:
                temp_cap.release()
    
    if cap is None:
        return

    # Adjustable parameters for the symmetrical trapezoid
    # These are fractions of the image dimensions to handle different resolutions
    top_width_pct = 0.4
    bottom_width_pct = 0.8
    top_y_pct = 0.3
    bottom_y_pct = 0.9
    
    # Vertical stretch factor for the output (to correct aspect ratio)
    height_scale = 1.5

    # Lens distortion coefficient (simple K1 radial distortion)
    k1 = 0.0
    
    # Toggle for calibration grid
    show_grid = False
    
    # Toggle for Auto-Lid Calibration
    auto_lid = HAS_LID_SENSOR
    lid_locked = False
    current_lid_angle = 0.0
    fov_scale = 1 # Adjusted default for rectangular appearance    
    # Auto Mode Viewport Controls
    auto_zoom = 1.0     # Controls size of the desk area
    auto_y_offset = 0.0 # Controls relative position (Near/Far on desk)
    
    # UI State
    show_mode = 0 # 0=Presentation (Result Only), 1=Setup (Source + Overlay)
    osd_message = ""
    osd_timer = 0

    window_name = "DeskView"
    cv2.namedWindow(window_name)
    
    show_help = False

    while True:
        ret, frame = cap.read()
        if not ret:
            print("Failed to capture frame")
            break

        # Read Lid Sensor if active
        if auto_lid and HAS_LID_SENSOR and not lid_locked:
            try:
                angle = read_lid_angle()
                if angle is not None:
                    # Smooth it slightly or use as is
                    current_lid_angle = angle
            except Exception:
                pass

        h, w = frame.shape[:2]
        center_x = w // 2

        # --- LENS DISTORTION CORRECTION ---
        # Approximate camera matrix (focal length ~ width)
        # This is a heuristic that works ok for visual adjustment
        cam_matrix = np.array([[w, 0, w/2], [0, w, h/2], [0, 0, 1]])
        dist_coeffs = np.array([k1, 0, 0, 0])
        
        # Apply undistortion
        # using newCameraMatrix=cam_matrix prevents zooming in/out artifacting too much, 
        # but we might lose pixels. Let's keep it simple.
        frame_undistorted = cv2.undistort(frame, cam_matrix, dist_coeffs)

        if auto_lid and HAS_LID_SENSOR:
            # --- AUTO MODE ---
            # Instead of replacing the whole flow, we will calculate the src_pts dynamically
            # based on the lid angle, effectively automating the "Manual Mode".
            
            # 1. Compute H for the full image
            # H maps Camera -> Desk (Rectified)
            H = compute_homography(h, w, current_lid_angle, fov_scale)
            
            # 2. Define a "Ideal Desk Rectangle" in the rectified space
            # We want this rectangle to be centered and of reasonable size.
            # Start with the image center in rectified coordinates? No, H coords are arbitrary.
            
            # Let's map the image center to find where "straight ahead" is.
            # Actually, standard approach:
            # We define a viewport on the desk plane.
            # Let's define the viewport relative to the image center's projection.
            
            # Map image center (w/2, h/2) to desk
            ctr_src = np.array([[[w/2, h/2]]], dtype=np.float32)
            ctr_dst = cv2.perspectiveTransform(ctr_src, H)[0][0]
            
            # Define rectangle size based on zoom
            # Base size = half width of original image?
            # It's in arbitrary units, but scaled by H.
            # Let's pick a size that roughly covers the central view.
            # We map (0, h/2) and (w, h/2) to see the horizontal spread at center line.
            
            line_src = np.array([[[0, h/2], [w, h/2]]], dtype=np.float32)
            line_dst = cv2.perspectiveTransform(line_src, H)[0]
            dist = np.linalg.norm(line_dst[1] - line_dst[0])
            
            rect_w = dist * 0.6 * auto_zoom
            rect_h = rect_w * 0.75 # 4:3 Aspect Ratio target? or 1.4 for A4?
            
            # Center it
            cx, cy = ctr_dst
            cy += auto_y_offset * rect_h # Shift near/far
            
            # Define corners of the Desk Rectangle
            desk_rect_pts = np.array([
                [cx - rect_w/2, cy - rect_h/2], # TL
                [cx + rect_w/2, cy - rect_h/2], # TR
                [cx + rect_w/2, cy + rect_h/2], # BR
                [cx - rect_w/2, cy + rect_h/2]  # BL
            ], dtype=np.float32).reshape(-1, 1, 2)
            
            # 3. Map this Desk Rectangle BACK to the Camera Image to get the Trapezoid
            # src_pts = inv(H) * desk_rect_pts
            H_inv = np.linalg.inv(H)
            src_pts_auto = cv2.perspectiveTransform(desk_rect_pts, H_inv)
            src_pts = src_pts_auto.reshape(4, 2)
            
            # 4. Fall through to the warping logic using these points!
            # We also need to set the Output sizes to match our Desk Rectangle aspect ratio.
            out_w = int(rect_w if rect_w > 100 else 1000) # Arbitrary scale, doesn't matter, just aspect
            out_h = int(rect_h if rect_h > 100 else 1000 * (rect_h/rect_w))
            
            # Normalize output size to something displayable (e.g. width=1000)
            target_w = 1000
            scale = target_w / out_w
            out_w = int(out_w * scale)
            out_h = int(out_h * scale)

            dst_pts = np.float32([
                [0, 0],       # TL
                [out_w, 0],   # TR
                [out_w, out_h], # BR
                [0, out_h]    # BL
            ])
            
            # Compute perspective transform for this specific crop
            M = cv2.getPerspectiveTransform(src_pts, dst_pts)
            
            # Warp
            warped = cv2.warpPerspective(frame_undistorted, M, (out_w, out_h))
            warped_flipped = cv2.flip(warped, -1)
            
        else:
            # --- MANUAL MODE ---
            # Calculate coordinates based on percentage parameters
            # Constrain percentages to stay within reasonable bounds
            top_width_pct = max(0.1, min(1.0, top_width_pct))
            bottom_width_pct = max(0.1, min(1.0, bottom_width_pct))
            
            # Calculate actual pixel values
            top_w_half = (w * top_width_pct) / 2
            bottom_w_half = (w * bottom_width_pct) / 2
            
            top_y = int(h * top_y_pct)
            bottom_y = int(h * bottom_y_pct)

            # Define Source Trapezoid (Top-Left, Top-Right, Bottom-Right, Bottom-Left)
            src_pts = np.float32([
                [center_x - top_w_half, top_y],   # TL
                [center_x + top_w_half, top_y],   # TR
                [center_x + bottom_w_half, bottom_y], # BR
                [center_x - bottom_w_half, bottom_y]  # BL
            ])

            # Define Destination Rectangle
            out_w = int(bottom_w_half * 2)
            out_h = int((bottom_y - top_y) * height_scale)

            dst_pts = np.float32([
                [0, 0],       # TL
                [out_w, 0],   # TR
                [out_w, out_h], # BR
                [0, out_h]    # BL
            ])

            # Compute Perspective Matrix
            M = cv2.getPerspectiveTransform(src_pts, dst_pts)
            
            # Warp (using the undistorted frame now)
            warped = cv2.warpPerspective(frame_undistorted, M, (out_w, out_h))
            
            # Flip Upside Down + Horizontal (-1)
            warped_flipped = cv2.flip(warped, -1)

        # --- GRID OVERLAY (CALIBRATION CHECK) ---
        if show_grid:
            grid_color = (0, 255, 0)
            # Vertical lines
            for x in range(0, out_w, 40):
                cv2.line(warped_flipped, (x, 0), (x, out_h), grid_color, 1)
            # Horizontal lines
            for y in range(0, out_h, 40):
                cv2.line(warped_flipped, (0, y), (out_w, y), grid_color, 1)

        # --- VISUALIZATION ---
        display_source = frame_undistorted.copy()
        
        # Draw the trapezoid on source
        guide_color = (0, 255, 0) if auto_lid else (0, 255, 255)
        pts_poly = src_pts.astype(int).reshape((-1, 1, 2))
        cv2.polylines(display_source, [pts_poly], True, guide_color, 2)
            
        if not auto_lid:
            # Draw handles for clarity
            for pt in src_pts:
                cv2.circle(display_source, (int(pt[0]), int(pt[1])), 5, (0, 0, 255), -1)

        # Select Output Frame based on Mode
        if show_mode == 0: # Presentation
            final_view = warped_flipped
        elif show_mode == 1: # Setup (Source)
            final_view = display_source
            
        vis_h, vis_w = final_view.shape[:2]
        vis = final_view.copy()

        # Clean UI Overlay
        if show_help:
            # Draw a semi-transparent background for help
            overlay = vis.copy()
            cv2.rectangle(overlay, (50, 50), (vis_w - 50, vis_h - 50), (0, 0, 0), -1)
            cv2.addWeighted(overlay, 0.8, vis, 0.2, 0, vis)
            
            help_lines = [
                "Controls:",
                "[TAB]   : Toggle View (Result/Setup)",
                "[H]     : Toggle This Help",
                "[C]     : Toggle Auto Mode" + (" (On)" if HAS_LID_SENSOR else " (N/A)"),
                "[F]     : Lock/Unlock Angle",
                "[V]     : Switch Camera",
                "[G]     : Toggle Calibration Grid",
                "[Q]     : Quit",
                "",
                "Auto Mode Adjustments:",
                "[Z / X] : Zoom In/Out",
                "[I / K] : Move View Near/Far",
                "[O / P] : Correct Perspective",
            ]
            
            y_start = 100
            for line in help_lines:
                cv2.putText(vis, line, (100, y_start), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
                y_start += 35
        else:
             # Minimal HUD - OSD Style
             if osd_timer > 0:
                 text_size = cv2.getTextSize(osd_message, cv2.FONT_HERSHEY_SIMPLEX, 1, 2)[0]
                 text_x = (vis_w - text_size[0]) // 2
                 text_y = vis_h - 50
                 # Shadow
                 cv2.putText(vis, osd_message, (text_x+2, text_y+2), cv2.FONT_HERSHEY_SIMPLEX, 1, (0,0,0), 3)
                 # Text
                 cv2.putText(vis, osd_message, (text_x, text_y), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
                 osd_timer -= 1
                 
             # Setup Mode Indicator
             if show_mode == 1:
                 cv2.putText(vis, "SETUP MODE (Input)", (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.7, guide_color, 2)
                 if lid_locked:
                      cv2.putText(vis, "LOCKED", (20, 80), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)

        cv2.imshow(window_name, vis)

        # Key Handling
        key = cv2.waitKey(1) & 0xFF
        step = 0.01
        
        if key != 255: # If a key was pressed
            # Reset OSD timer for feedback
            osd_timer = 30 # ~1 second at 30fps
            
        if key == ord('q'):
            break
        elif key == 9: # TAB Key
             show_mode = (show_mode + 1) % 2
             osd_message = "Presentation Mode" if show_mode == 0 else "Setup Mode"
        elif key == ord('h'): # Toggle Help
            show_help = not show_help
        elif key == ord('v'): # Switch Camera
             cap.release()
             # Cycle through common indices [0, 1, 2]
             next_idx = (current_camera_index + 1) % 3
             # Try up to 3 times to find a valid camera
             found = False
             for i in range(3):
                 candidate = (next_idx + i) % 3
                 temp_cap = cv2.VideoCapture(candidate)
                 if temp_cap.isOpened():
                     ret, _ = temp_cap.read()
                     if ret:
                         cap = temp_cap
                         current_camera_index = candidate
                         found = True
                         osd_message = f"Camera {current_camera_index}"
                         break
                     else:
                         temp_cap.release()
             
             if not found:
                 # Try to recover original if possible, or just fail gracefully (loop will handle it)
                 pass

        elif key == ord('c') or key == ord('C'): # Toggle Auto
            if HAS_LID_SENSOR:
                auto_lid = not auto_lid
                osd_message = "Auto Mode: " + ("ON" if auto_lid else "OFF")
        elif key == ord('f'): # Toggle Lock
             if auto_lid:
                 lid_locked = not lid_locked
                 osd_message = "Angle " + ("LOCKED" if lid_locked else "UNLOCKED")
        elif key == ord('z'): # Zoom In / Scale Rect
             if auto_lid:
                 auto_zoom += 0.05
                 osd_message = f"Zoom: {auto_zoom:.2f}x"
             else:
                 fov_scale += 0.05 # Recycles Key
        elif key == ord('x'): # Zoom Out
             if auto_lid:
                 auto_zoom = max(0.1, auto_zoom - 0.05)
                 osd_message = f"Zoom: {auto_zoom:.2f}x"
             else:
                 fov_scale -= 0.05
        # Use I/K to move the ROI in Auto Mode (Y-Offset)
        elif key == ord('i'):
             if auto_lid:
                 auto_y_offset -= 0.05
                 osd_message = f"Offset: {auto_y_offset:.2f}"
             else:
                 top_y_pct -= step
        elif key == ord('k'):
             if auto_lid:
                 auto_y_offset += 0.05
                 osd_message = f"Offset: {auto_y_offset:.2f}"
             else:
                 top_y_pct += step
        elif key == ord('w'): # Top Width +
            top_width_pct += step
        elif key == ord('s'): # Top Width -
            top_width_pct -= step
        elif key == ord('d'): # Bottom Width +
            bottom_width_pct += step
        elif key == ord('a'): # Bottom Width -
            bottom_width_pct -= step
        elif key == ord('j'): # Bottom Y -
            bottom_y_pct -= step
        elif key == ord('l'): # Bottom Y +
            bottom_y_pct += step
        elif key == ord('o'): # Stretch + (Manual) / FOV Scale + (Auto)
            if auto_lid:
                fov_scale += 0.05
                osd_message = f"Lens FOV: {fov_scale:.2f}"
            else:
                height_scale += 0.1
        elif key == ord('p'): # Stretch - (Manual) / FOV Scale - (Auto)
            if auto_lid:
                fov_scale -= 0.05
                osd_message = f"Lens FOV: {fov_scale:.2f}"
            else:
                height_scale -= 0.1
        elif key == ord('n'): # Distortion - 
            k1 -= 0.01
        elif key == ord('m'): # Distortion +
            k1 += 0.01
        elif key == ord('g'): # Toggle Grid
            show_grid = not show_grid
            
        # Ensure 'top Y' < 'bottom Y'
        if top_y_pct >= bottom_y_pct:
            top_y_pct = bottom_y_pct - 0.05

    cap.release()
    cv2.destroyAllWindows()

if __name__ == "__main__":
    main()
