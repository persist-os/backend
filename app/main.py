import json
import logging
import queue


from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
from app.routes import chat

import weave

# --- Initialize Weave for Monitoring ---
weave.init("content-backend")

# --- Log Capturing Setup ---
log_queue = queue.Queue()

class QueueHandler(logging.Handler):
    def emit(self, record):
        try:
            msg = self.format(record)
            log_queue.put(msg)
        except Exception:
            self.handleError(record)

handler = QueueHandler()
formatter = logging.Formatter('LOG: %(message)s')
handler.setFormatter(formatter)
logging.getLogger().addHandler(handler)

# --- FastAPI App Initialization ---
app = FastAPI(title="Content Backend")

app.include_router(chat.router, tags=["Chat"])

# Enable CORS for all origins (adjust for production security)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)



# --- API Routes ---
@app.get("/")
async def root():
    return {"message": "Backend is running"}


# --- Run the Server ---
if __name__ == '__main__':
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
