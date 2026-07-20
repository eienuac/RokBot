# Shared state for Web Server and GUI
active_bots = {}  # Format: {port: {"status": "running/stopped", "task": "Current Task", "logs": []}}

def update_bot_status(port, status, task=""):
    if port not in active_bots:
        active_bots[port] = {"status": status, "task": task, "logs": []}
    else:
        active_bots[port]["status"] = status
        if task:
            active_bots[port]["task"] = task

def add_log(port, message):
    if port in active_bots:
        active_bots[port]["logs"].append(message)
        # Keep only last 50 logs
        active_bots[port]["logs"] = active_bots[port]["logs"][-50:]
