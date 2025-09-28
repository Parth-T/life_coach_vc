from openai import OpenAI
client = OpenAI(base_url='http://localhost:8000/v1', api_key='not-used')
resp = client.chat.completions.create(
    model='meta-llama/Meta-Llama-3.1-8B-Instruct',
    messages=[
        {'role':'system','content':'Reply with {"hello":"world"} exactly.'},
        {'role':'user','content':'go'}
    ]
)
print(resp.choices[0].message.content)
