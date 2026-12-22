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


def test_numpy_views_and_bf16_conversion(runtime):
    utils = runtime.core.utils
    x = torch.tensor([[[[-2., .25, 4.]]]])
    for convert in (utils.to_numpy, utils.tensor2numpy):
        assert torch.from_numpy(convert(x)).data_ptr() == x.data_ptr()
        result = torch.from_numpy(convert(x.bfloat16()))
        torch.testing.assert_close(result, x)
        with pytest.raises(RuntimeError):
            convert(x.bfloat16().requires_grad_())
    with pytest.raises(ValueError):
        utils.tensor2numpy(x[0])
    array = x.numpy()
    assert utils.to_numpy(array) is array


@pytest.mark.parametrize("segmented", [False, True])
def test_bf16_sam_pixels(runtime, segmented):
    from types import SimpleNamespace
    from unittest.mock import Mock

    core = runtime.core
    fn = core.make_sam_mask_segmented if segmented else core.make_sam_mask
    wrapper = Mock()
    wrapper.predict.return_value = []
    image = torch.tensor([-1., .5, 2.], dtype=torch.bfloat16).expand(1, 8, 9, 3)
    seg = SimpleNamespace(bbox=(1, 1, 3, 4))
    fn(SimpleNamespace(sam_wrapper=wrapper), ((8, 9), [seg]), image, "center-1", 0, .9, 0, .7, False)
    pixels = wrapper.predict.call_args.args[0]
    assert pixels.shape == (8, 9, 3) and pixels.dtype.name == "uint8"
    assert pixels[0, 0].tolist() == [0, 127, 255]
    wrapper.release_device.assert_called_once()
