
from types import SimpleNamespace
from normalization import normalize_landmarks


# Create 21 sample landmarks.
hand = [
    SimpleNamespace(
        x=i * 0.01,
        y=i * 0.02,
        z=i * 0.005
    )
    for i in range(21)
]

# Test right hand.
right_features = normalize_landmarks(hand, "Right")

# Test left hand.
left_features = normalize_landmarks(hand, "Left")

assert right_features is not None
assert left_features is not None

assert len(right_features) == 63
assert len(left_features) == 63

# Wrist must become the origin.
assert right_features[0:3] == [0.0, 0.0, 0.0]

# Left hand should have mirrored X coordinates.
for i in range(0, 63, 3):
    assert abs(right_features[i] + left_features[i]) < 1e-9

    # Y and Z must remain identical.
    assert abs(right_features[i + 1] - left_features[i + 1]) < 1e-9
    assert abs(right_features[i + 2] - left_features[i + 2]) < 1e-9

print("Normalization tests passed!")
print("Feature count:", len(right_features))
print("First 9 features:", right_features[:9])
