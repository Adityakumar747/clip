"""Track a short title shot using a planar scene anchor and estimated camera intrinsics."""
from pathlib import Path
import cv2
import numpy as np

W, H, FPS = 288, 512, 12
K = np.array([[520., 0, W/2], [0, 520., H/2], [0, 0, 1.]])
PLANE = np.float32([[38, 74], [250, 74], [250, 438], [38, 438]])
WORLD = np.column_stack(((PLANE-[W/2,H/2])/520, np.zeros(4)))
CASCADE = Path(__file__).resolve().parents[2] / 'haarcascade_frontalface_default.xml'


def camera_pose(transform):
    pixels = cv2.perspectiveTransform(PLANE[None], transform)[0].astype(np.float64)
    ok, rotation, translation = cv2.solvePnP(WORLD, pixels, K, None, flags=cv2.SOLVEPNP_ITERATIVE)
    if not ok or not .5 < translation[2, 0] < 2:
        return np.zeros(6)
    # Project a point a little in front of the reference plane for parallax.
    origin = np.array([[0., 0., -.12]])
    point = cv2.projectPoints(origin, rotation, translation, K, None)[0].ravel()
    angles = cv2.RQDecomp3x3(cv2.Rodrigues(rotation)[0])[0]
    result = np.array([*(point-[144,256]), .88/(translation[2,0]-.12)-1, *angles])
    return np.clip(result, [-18,-44,-.12,-18,-18,-10], [18,44,.12,18,18,10])


def face_boxes(gray, detector):
    """Try rolled portraits when the frontal detector misses a tilted head."""
    def detect(frame):
        return detector.detectMultiScale(cv2.equalizeHist(frame),1.12,5,minSize=(32,32))
    upright = detect(gray)
    if len(upright):
        return upright
    for angle in (30, -30):
        transform = cv2.getRotationMatrix2D((W/2, H/2), angle, 1)
        rotated = cv2.warpAffine(gray, transform, (W, H))
        inverse = cv2.invertAffineTransform(transform)
        boxes = []
        for x, y, w, h in detect(rotated):
            cx, cy = inverse @ [x+w/2, y+h/2, 1]
            if 0 <= cx < W and 0 <= cy < H:
                boxes.append((round(cx-w/2),round(cy-h/2),int(w),int(h)))
        if boxes:
            return boxes
    return []


def track(source, cue, still=False):
    if not (cue.spatial or cue.face_safe):
        return cue, []
    face = cv2.CascadeClassifier(str(CASCADE))
    cap = cv2.VideoCapture(str(source))
    if not cap.isOpened():
        raise ValueError('Cannot read visual tracking source')
    cap.set(cv2.CAP_PROP_POS_MSEC, cue.start*1000)
    rate = cap.get(cv2.CAP_PROP_FPS) or 30
    matrix = np.eye(3)
    previous, points, boxes = None, None, []
    faces, path = [], []
    smooth = np.zeros(6)
    try:
        count, next_sample = 0, 0
        while count < rate*cue.seconds and cap.grab():
            now = count/rate
            count += 1
            if now + .0001 < next_sample:
                continue
            next_sample += 1/FPS
            ok, frame = cap.retrieve()
            if not ok:
                break
            gray = cv2.cvtColor(cv2.resize(frame,(W,H),interpolation=cv2.INTER_AREA),cv2.COLOR_BGR2GRAY)
            if len(path)%4 == 0 and not face.empty():
                boxes = face_boxes(gray, face)
                faces.extend((int(y),int(y+h)) for _,y,_,h in boxes)
            if cue.spatial and previous is not None and points is not None and len(points)>=12:
                moved, status, error = cv2.calcOpticalFlowPyrLK(previous,gray,points,None)
                good = (status.ravel()==1) & (error.ravel()<20)
                if good.sum()>=10:
                    step, inliers = cv2.findHomography(points[good],moved[good],cv2.RANSAC,2.0)
                    if step is not None and inliers.mean()>.58 and .8 < np.linalg.det(step[:2,:2]) < 1.25:
                        matrix = step @ matrix
                        smooth = .64*smooth + .36*camera_pose(matrix)
                    else:
                        matrix, smooth = np.eye(3), np.zeros(6)
                else:
                    matrix, smooth = np.eye(3), np.zeros(6)
            path.append((now, smooth.copy()))
            if still:
                break
            if cue.spatial:
                mask = np.full(gray.shape,255,np.uint8)
                for x,y,w,h in boxes if not face.empty() else []:
                    cv2.rectangle(mask,(int(x),int(y)),(int(x+w),int(y+h)),0,-1)
                points = cv2.goodFeaturesToTrack(gray,150,.012,9,mask=mask)
                previous = gray
            elif faces and len(path)>50:
                break
    finally:
        cap.release()
    if cue.face_safe and faces:
        margin = (66 if cue.stack else 48) + (16 if cue.spatial else 0)
        def cost(y):
            center = y*H/100
            intersections = sum(max(0, min(center+margin,b+8)-max(center-margin,a-8)) for a,b in faces)
            return intersections*10+abs(y-cue.position)
        # Faces are already occluded by the matte. Keep depth type near the
        # crown instead of moving it onto an opaque torso below the face.
        if cue.behind:
            top = float(np.percentile([a for a,_ in faces], 20))
            place = max(11,min(22,round(top*100/H - (6 if cue.stack else 5))))
        else:
            place = min(range(12,76),key=cost)
        cue = cue.model_copy(update={'position':place})
    return cue, path if cue.spatial and len(path)>1 else []
