"""Listens for "Hey Poopsik" on the Pi itself. Nothing leaves the Pi while it waits."""
import array
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODEL = HERE / "wake-model"
# "poop-seek", spelled out as sounds, with a few ways people might say the end
SOUNDS = [f"HH EY1 P UW1 P S {i} K" for i in ("IY1", "IY2", "IY0", "IH1", "IH0", "IH2")]
# boost, threshold. High wakes more easily, and is also fooled more easily
LEVELS = {"low": (1.5, 0.1), "normal": (2.0, 0.05), "high": (3.5, 0.02)}


class Wake:
    def __init__(self, level="normal", model=MODEL):
        import sherpa_onnx
        boost, threshold = LEVELS.get(level, LEVELS["normal"])
        words = Path("/tmp/pocket-tv-wake.txt")
        words.write_text("".join(f"{s} :{boost} #{threshold} @HEY_POOPSIK\n" for s in SOUNDS))
        end = "epoch-13-avg-2-chunk-16-left-64"
        self.spotter = sherpa_onnx.KeywordSpotter(
            tokens=str(model / "tokens.txt"), encoder=str(model / f"encoder-{end}.int8.onnx"),
            decoder=str(model / f"decoder-{end}.onnx"), joiner=str(model / f"joiner-{end}.int8.onnx"),
            keywords_file=str(words), num_threads=1, provider="cpu", max_active_paths=12)
        self.fresh()

    def fresh(self):
        self.stream = self.spotter.create_stream()

    def heard(self, pcm):
        """Takes 0.1 seconds of 16 kHz sound. True if that finished the phrase."""
        a = array.array("h", pcm)
        self.stream.accept_waveform(16000, [x / 32768 for x in a])
        hit = False
        while self.spotter.is_ready(self.stream):
            self.spotter.decode_stream(self.stream)
            if self.spotter.get_result(self.stream):
                hit = True
                self.spotter.reset_stream(self.stream)
        return hit
