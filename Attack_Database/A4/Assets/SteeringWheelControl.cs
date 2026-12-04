using UnityEngine;
public class SteeringWheelControl : MonoBehaviour
{
    private const int DeviceIndex = 0;
    private bool initialized;

    private void Start()
    {
        initialized = LogitechGSDK.LogiSteeringInitialize(false);
        if (!initialized)
        {
            Debug.LogWarning("Logitech steering wheel SDK initialization failed.");
            return;
        }

        LogitechGSDK.LogiStopSpringForce(DeviceIndex);
        LogitechGSDK.LogiStopConstantForce(DeviceIndex);
    }

    private void Update()
    {
        if (!initialized || !LogitechGSDK.LogiUpdate())
        {
            return;
        }

        if (LogitechGSDK.LogiIsConnected(DeviceIndex))
        {
            var state = LogitechGSDK.LogiGetStateCSharp(DeviceIndex);
            if (state.rgbButtons != null)
            {
                Debug.DrawRay(transform.position, Vector3.up * (state.lX / 10000f), Color.green);
            }
        }
    }

    private void OnDisable()
    {
        ShutdownSdk();
    }

    private void OnDestroy()
    {
        ShutdownSdk();
    }

    private void ShutdownSdk()
    {
        if (!initialized)
        {
            return;
        }

        LogitechGSDK.LogiStopSpringForce(DeviceIndex);
        LogitechGSDK.LogiStopConstantForce(DeviceIndex);
        LogitechGSDK.LogiSteeringShutdown();
        initialized = false;
    }
}
