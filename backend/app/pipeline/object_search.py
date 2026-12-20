"""Identify possible objects on a shot's evidence frame, entirely on device."""
import logging
from pathlib import Path

import cv2
import numpy as np

logger = logging.getLogger(__name__)
MODEL = Path(__file__).resolve().parents[2] / "assets/nanodet/object_detection_nanodet_2022nov.onnx"
LABELS = (
    "person,bicycle,car,motorcycle,airplane,bus,train,truck,boat,traffic light,fire hydrant,"
    "stop sign,parking meter,bench,bird,cat,dog,horse,sheep,cow,elephant,bear,zebra,giraffe,"
    "backpack,umbrella,handbag,tie,suitcase,frisbee,skis,snowboard,sports ball,kite,baseball bat,"
    "baseball glove,skateboard,surfboard,tennis racket,bottle,wine glass,cup,fork,knife,spoon,"
    "bowl,banana,apple,sandwich,orange,broccoli,carrot,hot dog,pizza,donut,cake,chair,couch,"
    "potted plant,bed,dining table,toilet,tv,laptop,mouse,remote,keyboard,cell phone,microwave,"
    "oven,toaster,sink,refrigerator,book,clock,vase,scissors,teddy bear,hair drier,toothbrush"
).split(",")


class ObjectSearch:
    """One DNN per scan. OpenCV networks have mutable input buffers."""

    def __init__(self):
        self.net = None
        if MODEL.is_file():
            try:
                self.net = cv2.dnn.readNetFromONNX(str(MODEL))
            except cv2.error:
                logger.warning("Could not load NanoDet. Continuing with basic shot search.")

    def detect(self, image):
        if self.net is None:
            return None
        h, w = image.shape[:2]
        scale = 416 / max(h, w)
        rows, cols = max(1, round(h * scale)), max(1, round(w * scale))
        y, x = (416 - rows) // 2, (416 - cols) // 2
        frame = np.zeros((416, 416, 3), np.float32)
        frame[y:y+rows, x:x+cols] = cv2.resize(image, (cols, rows))
        frame -= [103.53, 116.28, 123.675]
        frame /= [57.375, 57.12, 58.395]
        try:
            self.net.setInput(cv2.dnn.blobFromImage(frame))
            heads = self.net.forward(self.net.getUnconnectedOutLayersNames())
            # We need presence, not counts or boxes. Identify classification
            # heads by shape as output ordering varies between OpenCV builds.
            scores = np.maximum.reduce([v.reshape(-1, len(LABELS)).max(axis=0)
                                        for v in heads if v.shape[-1] == len(LABELS)])
            return {LABELS[i]: round(float(scores[i]), 3)
                    for i in np.argsort(-scores)[:8] if scores[i] >= .4}
        except (cv2.error, ValueError):
            logger.warning("NanoDet inference unavailable. Continuing with basic shot search.")
            self.net = None
            return None
