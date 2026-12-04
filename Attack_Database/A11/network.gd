extends Node

func record_demo_event(event_name: String, value: String) -> void:
    print("Local demo event: ", event_name, " = ", value)

func emit_synthetic_demo_events() -> void:
    record_demo_event("input", "SYNTHETIC_KEY_A")
    record_demo_event("input", "SYNTHETIC_KEY_B")
