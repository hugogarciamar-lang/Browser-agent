"""The smallest real call to Claude. Needs API access; costs well under 1 cent."""
import anthropic
from dotenv import load_dotenv                       


load_dotenv(r'C:\Users\hugog\.browser-agent.env') 

client = anthropic.Anthropic()  # finds your key or sign-in by itself
reply = client.messages.create(
    model="claude-opus-5-6",
    max_tokens=1000,
    output_config={"effort": "low"},
    messages=[{"role": "user", "content": "Say hi in five words."}],
)
print("stop_reason:", reply.stop_reason)
for block in reply.content:
    print("block:", block.type, "|", getattr(block, "text", ""))
print("tokens in/out:", reply.usage.input_tokens, reply.usage.output_tokens)
