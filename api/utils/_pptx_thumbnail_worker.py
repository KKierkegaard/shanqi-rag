#!/usr/bin/env python3
"""
Subprocess thumbnail generator for PPTX files.
Receives base64-encoded file bytes via stdin, outputs base64-encoded PNG to stdout.
Isolates aspose.slides crashes (SIGABRT) from the main process.
"""
import sys
import base64
import signal
from io import BytesIO

# Ignore SIGABRT in child process
signal.signal(signal.SIGABRT, signal.SIG_IGN)

try:
    import aspose.pydrawing as drawing
    import aspose.slides as slides
except ImportError:
    sys.exit(1)

input_b64 = sys.stdin.buffer.read().strip()
if not input_b64:
    sys.exit(1)

try:
    blob = base64.b64decode(input_b64)
except Exception:
    sys.exit(1)

try:
    with slides.Presentation(BytesIO(blob)) as presentation:
        buffered = BytesIO()
        scale = 0.03
        img = None
        for _ in range(10):
            presentation.slides[0].get_thumbnail(scale, scale).save(
                buffered, drawing.imaging.ImageFormat.png)
            img = buffered.getvalue()
            if len(img) >= 64000:
                scale = scale / 2.0
                buffered = BytesIO()
            else:
                break
    sys.stdout.buffer.write(base64.b64encode(img))
except Exception:
    sys.exit(1)
