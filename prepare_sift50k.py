"""Build the small SHIFT-ANN input from byte ranges of the public ANN-Benchmarks SIFT file."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
from tempfile import NamedTemporaryFile, TemporaryDirectory

import numpy as np


URL = "https://ann-benchmarks.com/sift-128-euclidean.hdf5"
SEED = 42
# Verified with h5py. Both datasets are contiguous, little-endian float32 matrices.
HEADER_SHA256 = "b1aac1726b78f015adc21d9032fed68fd64102d275d93ff88192a34315c8be81"
TRAIN_OFFSET = 6240
TEST_OFFSET = 512006240
FILE_SIZE = 525128288
ROW_BYTES = 128 * 4


def read_range(first, size):
    last = first + size - 1
    with TemporaryDirectory() as tmp:
        headers = Path(tmp) / "response.txt"
        request = [
            "curl", "--silent", "--show-error", "--fail", "--location",
            "--retry", "2", "--max-time", "90", "--range", f"{first}-{last}",
            "--max-filesize", str(size), "--dump-header", str(headers),
            f"{URL}?bytes={first}-{last}",
        ]
        body = subprocess.check_output(request)
        response = headers.read_text(encoding="latin-1")
        ranges = re.findall(r"^Content-Range:\s*bytes\s+(\d+)-(\d+)/(\d+)\s*$",
                            response, re.MULTILINE | re.IGNORECASE)
        if not ranges or tuple(map(int, ranges[-1])) != (first, last, FILE_SIZE):
            raise ValueError(f"Unexpected server response for bytes {first}-{last}")
        if len(body) != size:
            raise ValueError("Incomplete byte range")
        return body


def read_rows(offset, start, count):
    data = read_range(offset + int(start) * ROW_BYTES, count * ROW_BYTES)
    return np.frombuffer(data, dtype="<f4").reshape(count, 128)


def pack_values(matrix):
    if not np.all(np.isfinite(matrix)) or matrix.min() < 0 or matrix.max() > 255:
        raise ValueError("SIFT values outside the expected byte range")
    packed = matrix.astype(np.uint8)
    if not np.array_equal(matrix, packed.astype(np.float32)):
        raise ValueError("Conversion would change the descriptors")
    return packed


def main():
    if sha256(read_range(0, 65_536)).hexdigest() != HEADER_SHA256:
        raise ValueError("HDF5 source header changed. Recheck its dataset offsets.")
    rng = np.random.default_rng(SEED)
    # Fetch one 2,000-row block per 40,000 rows for a bounded download.
    starts = np.arange(25) * 40_000 + rng.integers(0, 38_001, size=25)
    def fetch(start):
        return read_rows(TRAIN_OFFSET, start, 2_000)
    with ThreadPoolExecutor(max_workers=3) as workers:
        base = pack_values(np.concatenate(list(workers.map(fetch, starts))))
    base_ids = np.concatenate([np.arange(i, i + 2_000) for i in starts])
    order = rng.permutation(len(base))
    query_ids = rng.choice(10_000, size=2_000, replace=False)
    queries = pack_values(read_rows(TEST_OFFSET, 0, 10_000)[query_ids])
    groups = {
        "calibration": order[:5_000],
        "initial": order[5_000:25_000],
        "future": order[25_000:],
    }
    arrays = {}
    for name, positions in groups.items():
        arrays[name] = base[positions]
        arrays[name + "_ids"] = base_ids[positions].astype(np.int32)
    for name, positions in (("online", slice(0, 1_000)),
                            ("validation", slice(1_000, 1_500)),
                            ("test", slice(1_500, 2_000))):
        arrays[name] = queries[positions]
        arrays[name + "_ids"] = query_ids[positions].astype(np.int32)
    arrays["provenance"] = np.array(json.dumps({
        "source": URL, "seed": SEED, "train_block_starts": starts.tolist(),
        "train_block_length": 2_000, "header_sha256": HEADER_SHA256,
        "metric": "squared L2 on float32", "ids": "zero-based source row IDs; train/test namespaces are separate",
    }))
    output = Path("shiftann_sift50k.npz")
    with NamedTemporaryFile(dir=output.resolve().parent, suffix=".npz", delete=False) as tmp:
        pending = Path(tmp.name)
    try:
        np.savez_compressed(pending, **arrays)
        with np.load(pending, allow_pickle=False) as saved:
            for name, values in arrays.items():
                np.testing.assert_array_equal(saved[name], values)
        pending.replace(output)
    finally:
        pending.unlink(missing_ok=True)
    print(output.resolve(), output.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
