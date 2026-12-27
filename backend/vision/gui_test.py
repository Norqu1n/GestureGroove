
import cv2

cap = cv2.VideoCapture(0)

if not cap.isOpened():
    print("Camera could not open")
    exit()

print("Press Q to close the window")

while True:
    success, frame = cap.read()

    if not success:
        break

    cv2.imshow("OpenCV GUI Test", frame)

    if cv2.waitKey(1) & 0xFF == ord("q"):
        break

cap.release()
cv2.destroyAllWindows()
