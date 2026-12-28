"""Launch the local FastAPI and WebSocket backend."""
import uvicorn

if __name__ == '__main__':
    print('Open http://127.0.0.1:8765  •  Ctrl+C to stop', flush=True)
    uvicorn.run('app:app', host='127.0.0.1', port=8765, log_level='info')
