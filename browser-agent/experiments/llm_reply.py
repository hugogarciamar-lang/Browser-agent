"""What does an LLM's reply look like in Python? No API key, no Docker, no cost."""
from anthropic.types import Message

reply = Message.model_validate({
    "id": "msg_1", "type": "message", "role": "assistant", "model": "fake",
    "stop_reason": "tool_use", "stop_sequence": None,
    "usage": {"input_tokens": 900, "output_tokens": 40},
    "content": [
        {"type": "text", "text": "I'll open the cart."},
        {"type": "tool_use", "id": "toolu_1", "name": "click",
         "input": {"element_id": 57, "reason": "the cart link"}},
    ],
})

print("stop_reason:", reply.stop_reason)
for block in reply.content:
    print("block:", block.type)
    if block.type == "tool_use":
        print("  name: ", block.name)
        print("  input:", block.input, type(block.input))
