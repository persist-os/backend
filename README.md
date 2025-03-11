### Backend for Content 

This is the backend for the Content mobile app. It is a FastAPI server 
that connects to the Convex database and runs AI agent flows to generate
insights and engage in chat with the user. 

### Installation
Set up your Python environment
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### Running the server
```bash
uvicorn main:app --reload
```

### Running tests
```bash
cd tests
pytest

# To interactive chat
python test_chat.py
```

