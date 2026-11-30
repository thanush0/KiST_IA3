import argparse, signal, logging
from agent import Agent

def main():
    parser=argparse.ArgumentParser(description="InsiderGuard transparent laboratory endpoint agent")
    parser.add_argument("--once",action="store_true",help="collect one interval and attempt delivery")
    args=parser.parse_args(); agent=Agent()
    if args.once:
        try: agent.enroll()
        except Exception as e: print(f"Enrollment failed: {type(e).__name__}: {e}"); agent.client.close(); raise SystemExit(2)
        agent.collect_once(); agent.client.close(); return
    signal.signal(signal.SIGINT,lambda *_:agent.stop())
    if hasattr(signal,"SIGTERM"): signal.signal(signal.SIGTERM,lambda *_:agent.stop())
    agent.start()

if __name__=="__main__": main()
