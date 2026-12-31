"""Listens for "Hey Poopsik," and for "stop listening," on the Pi itself. Nothing leaves the Pi while it waits."""
import array
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODEL = HERE / "wake-model"
# "poop-seek", spelled out as sounds, with a few ways people might say the end
SOUNDS = [f"HH EY1 P UW1 P S {i} K" for i in ("IY1", "IY2", "IY0", "IH1", "IH0", "IH2")]
# "stop listening." In a test with 30 voices, this caught 83 of 90, and mistook 3 of 165 other sentences, all "start listening"
STOP = [f"S T AA1 P L IH1 {end} :0.5 #0.3 @STOP" for end in ("S AH0 N IH0 NG", "S N IH0 NG", "S IH0 N IH0 NG", "S AH0 N IY0 NG")]
# boost, threshold. High wakes more easily, and is also fooled more easily
LEVELS = {"low": (1.5, 0.1), "normal": (2.0, 0.05), "high": (3.5, 0.02)}


class Wake:
    def __init__(self, level="normal", model=MODEL):
        import sherpa_onnx
        boost, threshold = LEVELS.get(level, LEVELS["normal"])
        words = Path("/tmp/pocket-tv-wake.txt")
        words.write_text("".join(f"{s} :{boost} #{threshold} @HEY_POOPSIK\n" for s in SOUNDS) + "\n".join(STOP) + "\n")
        end = "epoch-13-avg-2-chunk-16-left-64"
        self.spotter = sherpa_onnx.KeywordSpotter(
            tokens=str(model / "tokens.txt"), encoder=str(model / f"encoder-{end}.int8.onnx"),
            decoder=str(model / f"decoder-{end}.onnx"), joiner=str(model / f"joiner-{end}.int8.onnx"),
            keywords_file=str(words), num_threads=1, provider="cpu", max_active_paths=12)
        self.fresh()

    def fresh(self):
        self.stream = self.spotter.create_stream()

    def heard(self, pcm):
        """Takes 0.1 seconds of 16 kHz sound. True if that finished his name. self.stop is True if it finished "stop listening"."""
        a = array.array("h", pcm)
        self.stream.accept_waveform(16000, [x / 32768 for x in a])
        hit = self.stop = False
        while self.spotter.is_ready(self.stream):
            self.spotter.decode_stream(self.stream)
            got = self.spotter.get_result(self.stream)
            if got:
                hit, self.stop = hit or got != "STOP", self.stop or got == "STOP"
                self.spotter.reset_stream(self.stream)
        return hit
