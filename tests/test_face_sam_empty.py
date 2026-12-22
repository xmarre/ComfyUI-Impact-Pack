from unittest.mock import Mock, call

import numpy as np
import pytest
import torch

from detailer_hook_cases import saved_inputs
from test_detailer_hooks import runtime, state  # noqa: F401


@pytest.mark.parametrize("empty", [True, False])
def test_sam_only_with_boxes(runtime, state, monkeypatch, empty):
    args = saved_inputs("sampler", 51)
    args.update({k: state.arguments[k] for k in ("image", "model", "clip", "vae", "positive", "negative")})
    box = (0, 0, 64, 64)
    detector, fallback = Mock(), Mock()
    seg = runtime.core.SEG(None, np.ones((64, 64), np.float32), 1., box, box, "face")
    detector.detect.return_value = ((64, 64), [] if empty else [seg])
    sam = Mock(return_value=torch.zeros(64, 64))
    monkeypatch.setattr(runtime.core, "make_sam_mask", sam)
    result = runtime.pack.FaceDetailer().doit(**dict(args, bbox_detector=detector, sam_model_opt=object(),
                                                    segm_detector_opt=fallback, guide_size=64, max_size=64, noise_mask_feather=0))
    assert detector.setAux.call_args_list == [call("face"), call(None)]
    fallback.detect.assert_not_called()
    assert sam.call_count == int(not empty)
    assert not result[3].any()
    if empty:
        torch.testing.assert_close(result[0], args["image"])
