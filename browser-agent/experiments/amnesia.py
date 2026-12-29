def fake_ai(page, history):
    """Same input -> same output. It only knows what you pass in."""
    for button in ["Search", "Menu"]:
        if button in page and not any(button in line and "failed" in line for line in history):
            return button
    return "done"

def click(button):
    if button == "Search":
        raise RuntimeError("a banner covers it")

def run(remember):
    history = []
    for step in range(4):
        choice = fake_ai("Search Menu", history if remember else [])
        print(f"  step {step}: {choice}")
        if choice in ("done", "Menu"):
            return
        try:
            click(choice)
        except RuntimeError as error:
            history.append(f"{choice} failed: {error}")
    print("  out of steps")

print("no memory:"); run(remember=False)
print("memory:"); run(remember=True)