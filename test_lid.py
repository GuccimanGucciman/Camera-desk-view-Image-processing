try:
    from pybooklid import read_lid_angle
    print("Import successful")
    try:
        angle = read_lid_angle()
        print(f"Angle: {angle}")
    except Exception as e:
        print(f"Error reading angle: {e}")
except ImportError as e:
    print(f"Import failed: {e}")
