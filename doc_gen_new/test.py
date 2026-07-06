from openai import OpenAI

client = OpenAI(api_key="EMPTY", base_url="http://localhost:8000/v1")

response = client.chat.completions.create(
    model="my-qwen",
    messages=[{"role": "user", "content": "你好，请简单介绍一下你自己"}],
)
print(response.choices[0].message.content)