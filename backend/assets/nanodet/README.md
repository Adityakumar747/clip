# Local object search

The unmodified [NanoDet Plus model from OpenCV Zoo](https://github.com/opencv/opencv_zoo/tree/main/models/object_detection_nanodet)
is distributed under the accompanying [Apache 2.0 license](LICENSE).
The [Git LFS pointer](https://raw.githubusercontent.com/opencv/opencv_zoo/main/models/object_detection_nanodet/object_detection_nanodet_2022nov.onnx)
records SHA-256 `4b82da9944b88577175ee23a459dce2e26e6e4be573def65b1055dc2d9720186`.

ClipStudio uses the highest class scores on each shot's evidence frame.
Labels are estimates among 80 COCO categories. They do not identify people,
brands, intent, or actions. No network request is needed at runtime.
