using UnityEngine;

namespace JASSIM.UnityEngine
{
    /// <summary>
    /// Lightweight orbit/pan/zoom camera for generated runtime scenes.
    /// Uses Unity's built-in input API so it works without an extra input package.
    /// </summary>
    public sealed class SceneOrbitController : MonoBehaviour
    {
        [SerializeField] private Vector3 focusPoint = Vector3.zero;
        [SerializeField, Min(0.25f)] private float distance = 8f;
        [SerializeField] private float minDistance = 1.5f;
        [SerializeField] private float maxDistance = 2500f;
        [SerializeField] private float rotateSensitivity = 0.18f;
        [SerializeField] private float zoomSensitivity = 0.12f;
        [SerializeField] private float minPitch = -85f;
        [SerializeField] private float maxPitch = 85f;

        private float yaw;
        private float pitch;
        private Vector2 previousPinch;
        private bool hadTwoTouches;

        private void Awake()
        {
            Vector3 offset = transform.position - focusPoint;
            if (offset.sqrMagnitude < 0.0001f)
                offset = new Vector3(0f, 2f, -distance);

            distance = Mathf.Clamp(offset.magnitude, minDistance, maxDistance);
            Vector3 angles = Quaternion.LookRotation(-offset.normalized, Vector3.up).eulerAngles;
            yaw = transform.eulerAngles.y;
            pitch = NormalizePitch(transform.eulerAngles.x);
            if (float.IsNaN(yaw) || float.IsInfinity(yaw)) yaw = angles.y;
            if (float.IsNaN(pitch) || float.IsInfinity(pitch)) pitch = angles.x;
            ApplyCamera();
        }

        public void SetFocus(Vector3 point, float preferredDistance)
        {
            focusPoint = point;
            distance = Mathf.Clamp(preferredDistance, minDistance, maxDistance);
            ApplyCamera();
        }

        private void LateUpdate()
        {
            HandleTouchInput();
            HandleMouseInput();
            ApplyCamera();
        }

        private void HandleTouchInput()
        {
            if (Input.touchCount == 1)
            {
                Touch touch = Input.GetTouch(0);
                hadTwoTouches = false;
                if (touch.phase == TouchPhase.Moved)
                    Rotate(touch.deltaPosition);
            }
            else if (Input.touchCount >= 2)
            {
                Touch first = Input.GetTouch(0);
                Touch second = Input.GetTouch(1);
                Vector2 current = second.position - first.position;
                if (hadTwoTouches)
                {
                    float delta = current.magnitude - previousPinch.magnitude;
                    Zoom(-delta * zoomSensitivity * 0.01f);
                }
                previousPinch = current;
                hadTwoTouches = true;
            }
            else
            {
                hadTwoTouches = false;
            }
        }

        private void HandleMouseInput()
        {
            if (Input.GetMouseButton(0))
                Rotate(new Vector2(Input.GetAxis("Mouse X"), Input.GetAxis("Mouse Y")) * 12f);

            float wheel = Input.GetAxis("Mouse ScrollWheel");
            if (Mathf.Abs(wheel) > 0.0001f)
                Zoom(-wheel * 8f);
        }

        private void Rotate(Vector2 delta)
        {
            yaw += delta.x * rotateSensitivity;
            pitch = Mathf.Clamp(pitch - delta.y * rotateSensitivity, minPitch, maxPitch);
        }

        private void Zoom(float amount)
        {
            distance = Mathf.Clamp(distance * (1f + amount), minDistance, maxDistance);
        }

        private void ApplyCamera()
        {
            Quaternion rotation = Quaternion.Euler(pitch, yaw, 0f);
            transform.position = focusPoint + rotation * new Vector3(0f, 0f, -distance);
            transform.rotation = rotation;
        }

        private static float NormalizePitch(float value)
        {
            if (value > 180f) value -= 360f;
            return Mathf.Clamp(value, -85f, 85f);
        }
    }
}
