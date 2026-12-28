import os

# The text-recognition library reports usage to Microsoft unless this is set before it is loaded. Its function
# disable_telemetry_events() is not enough: it still connects. Tried on 28 December 2026 with onnxruntime 1.32.
os.environ["ORT_DISABLE_TELEMETRY"] = "1"
