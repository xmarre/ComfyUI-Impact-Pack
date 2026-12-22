import pytest
import torch

from test_detailer_hooks import runtime  # noqa: F401


@pytest.mark.parametrize("channels", [3, 4])
def test_bf16_resize_matches_float_pillow_path(runtime, channels):
    source = torch.rand(2, 17, 29, channels).bfloat16()
    resize = runtime.core.utils.tensor_resize
    result = resize(source, 19, 13)
    assert result.shape == (2, 13, 19, channels)
    torch.testing.assert_close(result, resize(source.float(), 19, 13), rtol=0, atol=0)
