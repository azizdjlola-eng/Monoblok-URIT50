# Test LIS server: real bk280_listener on 127.0.0.1, DB lookups faked.
import os, sys, json, time
REPO = sys.argv[1]
PORT = int(sys.argv[2])
TUNE = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIO_DATA_DIR"] = os.path.join(HERE, "bd_%d_%d" % (PORT, int(time.time())))
os.environ["BIO_LOG_DIR"] = os.path.join(HERE, "bl_%d_%d" % (PORT, int(time.time())))
os.environ["BIO_XIZMAT_SUFFIX"] = "_bench%d" % PORT
sys.path.insert(0, REPO)
import bio_protokol as bp
import bk280_listener as bl

_orig_tune = bp._tune
def _tune(key, default):
    return TUNE[key] if key in TUNE else _orig_tune(key, default)
bp._tune = _tune

def fake_lookup(sid):
    return {"patient": {"bemor_id": 1, "fish": "Bemor " + sid[-4:], "yosh": 30, "jins": "Erkak",
                        "tugilgan_sana": None, "telefon": "", "order_id": 1, "sample_id": sid,
                        "sana_vaqt": None},
            "tests": [{"test_id": 39, "nomi": "ALT", "guruh": ""}]}
bp.lookup_order = fake_lookup
bp.retest_queue_get = lambda sid: None
bl.get_order_by_sample_id = lambda sid: None

cfg = {"model": "biobase_bk", "protocol": "hl7", "connection_type": "tcp_server",
       "ip": "127.0.0.1", "port": PORT, "lis_port": 0, "ack_style": "byte", "encoding": "ascii"}
bl.start_bk280_listener(cfg=cfg)
print("READY", flush=True)
try:
    while True:
        time.sleep(0.5)
except KeyboardInterrupt:
    pass
