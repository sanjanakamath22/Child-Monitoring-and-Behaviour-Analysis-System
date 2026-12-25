import cv2
import os
import math
from ultralytics import YOLO

model = YOLO("yolov8n-pose.pt")


def angle(a, b, c):
    ba = (a[0] - b[0], a[1] - b[1])
    bc = (c[0] - b[0], c[1] - b[1])

    dot = ba[0] * bc[0] + ba[1] * bc[1]
    mag1 = math.hypot(*ba)
    mag2 = math.hypot(*bc)

    if mag1 == 0 or mag2 == 0:
        return 180

    value = max(-1, min(1, dot / (mag1 * mag2)))
    return math.degrees(math.acos(value))


def analyze_video(video_path, output_path):

    if not os.path.exists(video_path):
        raise FileNotFoundError("Video file not found")

    cap = cv2.VideoCapture(video_path)

    if not cap.isOpened():
        raise ValueError("Unable to open video")

    fps = cap.get(cv2.CAP_PROP_FPS)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    if fps <= 0:
        fps = 25

    writer = cv2.VideoWriter(
        output_path,
        cv2.VideoWriter_fourcc(*"mp4v"),
        fps,
        (width, height)
    )

    activities = set()
    total_frames = 0
    previous_hip_y = None
    previous_center_x = None
    movement_count = 0

    while True:
        success, frame = cap.read()

        if not success:
            break

        results = model(frame, verbose=False)

        for result in results:

            if result.keypoints is None:
                continue

            if len(result.keypoints.xy) == 0:
                continue

            # Select the largest detected person
            boxes = result.boxes
            if boxes is None or len(boxes) == 0:
                continue

            areas = (
                (boxes.xyxy[:, 2] - boxes.xyxy[:, 0]) *
                (boxes.xyxy[:, 3] - boxes.xyxy[:, 1])
            )

            person_index = int(areas.argmax())
            points = result.keypoints.xy[person_index].cpu().numpy()

            if len(points) < 17:
                continue

            left_hip = points[11]
            right_hip = points[12]
            left_knee = points[13]
            right_knee = points[14]
            left_ankle = points[15]
            right_ankle = points[16]

            hip = (left_hip + right_hip) / 2
            center_x = float(hip[0])
            hip_y = float(hip[1])

            left_angle = angle(
                left_hip, left_knee, left_ankle
            )
            right_angle = angle(
                right_hip, right_knee, right_ankle
            )

            average_angle = (left_angle + right_angle) / 2

            activity = "Standing"

            if average_angle < 125:
                activity = "Sitting"

            if previous_center_x is not None:
                movement = abs(center_x - previous_center_x)

                if movement > width * 0.015:
                    movement_count += 1
                else:
                    movement_count = max(0, movement_count - 1)

                if movement_count >= 3:
                    activity = "Walking"

            if previous_hip_y is not None:
                upward_movement = previous_hip_y - hip_y

                if upward_movement > height * 0.06:
                    activity = "Possible Jumping"

            previous_hip_y = hip_y
            previous_center_x = center_x

            activities.add(activity)

            x1, y1, x2, y2 = map(
                int, boxes.xyxy[person_index].cpu().numpy()
            )

            cv2.rectangle(
                frame, (x1, y1), (x2, y2),
                (144, 238, 144), 2
            )

            cv2.putText(
                frame,
                activity,
                (x1, max(y1 - 10, 20)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 180, 0),
                2
            )

            result.plot()

        writer.write(frame)
        total_frames += 1

    cap.release()
    writer.release()

    return {
        "total_frames": total_frames,
        "activities": sorted(activities),
        "output_path": output_path
    }