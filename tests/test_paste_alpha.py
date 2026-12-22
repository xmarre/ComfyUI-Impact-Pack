import pytest
import torch

from test_detailer_hooks import runtime  # noqa: F401


@pytest.mark.parametrize("device", ["cpu"] + (["cuda"] if torch.cuda.is_available() else []))
@pytest.mark.parametrize("dtype", [torch.float16, torch.bfloat16, torch.float32, torch.float64])
@pytest.mark.parametrize("da", [None, 0., .5, 1.])
@pytest.mark.parametrize("sa", [None, 0., .5, 1.])
@pytest.mark.parametrize("mask", [0., .5, 1.])
def test_source_over(runtime, device, dtype, da, sa, mask):
    def pixel(value, alpha):
        return torch.tensor([value]*3 + ([] if alpha is None else [alpha]),
                            device=device, dtype=dtype)[None, None, None]
    dst, src = pixel(0., da).repeat(2, 1, 2, 1), pixel(1., sa).repeat(1, 1, 2, 1)
    runtime.core.utils.tensor_paste(dst, src, (0, 0), torch.full((2, 2, 2, 1), mask, device=device))
    weight = (1 if sa is None else sa) * mask
    total = weight + (1 - weight) * (1 if da is None else da)
    expected = pixel(weight / total if total else 0, None if da is None else total)
    torch.testing.assert_close(dst, expected.expand_as(dst))


def test_invalid_and_clipped(runtime):
    dst = torch.zeros(1, 1, 4, 3)
    mask = torch.ones(1, 1, 4, 1)
    src = torch.ones_like(dst)
    mask[0, 0, 1] = float('inf')
    src[0, 0, 2, 0] = float('nan')
    runtime.core.utils.tensor_paste(dst, src, (-1, 0), mask)
    assert dst[0, 0, 2].sum() == dst.sum() == 3


def test_overlapping_regions(runtime):
    dst = torch.rand(1, 1026, 1024, 3)
    expected = dst[:, :-1].clone()
    runtime.core.utils.tensor_paste(dst, dst[:, :-1], (0, 1), torch.ones(1, 1025, 1024, 1))
    torch.testing.assert_close(dst[:, 1:], expected)


def test_batch_weights_and_clipping(runtime):
    dst = torch.ones(2, 1, 2, 4)
    src = torch.zeros(2, 1, 1, 4)
    src[..., 3] = 1
    mask = torch.tensor([.25, .75]).view(2, 1, 1, 1)
    runtime.core.utils.tensor_paste(dst, src, (0, 0), mask)
    torch.testing.assert_close(dst[:, 0, 0, 0], torch.tensor([.75, .25]))
    assert (dst[:, :, 1] == 1).all()


@pytest.mark.parametrize("dtype", [torch.float16, torch.bfloat16, torch.float32, torch.float64])
@pytest.mark.parametrize("src_channels", [3, 4])
@pytest.mark.parametrize("dst_channels", [3, 4])
def test_opaque_over_invalid(runtime, dtype, src_channels, dst_channels):
    dst = torch.full((2, 1, 2, dst_channels), float("nan"), dtype=dtype)
    src = torch.full((1, 1, 2, src_channels), .5, dtype=dtype)
    src[..., 3:] = 1
    runtime.core.utils.tensor_paste(dst, src, (0, 0), torch.ones(2, 1, 2, 1))
    assert (dst[..., :3] == .5).all() and (dst[..., 3:] == 1).all()


def test_exclude_only_zero_contributions(runtime, caplog):
    dst = torch.full((1, 1, 5, 4), .25)
    dst[..., :2, 0] = float("nan")
    dst[..., 0, 3] = 0
    src = torch.full_like(dst, .5)
    src[..., 2:, 0] = float("nan")
    src[..., 2, 3] = 0
    mask = torch.ones(1, 1, 5, 1)
    mask[..., 3, :] = 0
    with caplog.at_level("DEBUG", logger=runtime.core.utils.__name__):
        runtime.core.utils.tensor_paste(dst, src, (0, 0), mask)
    assert (dst[0, 0, 0] == .5).all()
    assert torch.isnan(dst[0, 0, 1, 0])  # contributing background stays invalid
    assert (dst[0, 0, 2:] == .25).all()
    assert "retained 3 of 5" in caplog.text


def test_resize_precision_and_invalid_support(runtime):
    dst = torch.zeros(1, 4, 4, 3, dtype=torch.float64)
    mask = torch.full((1, 2, 2, 1), .12345678901234568, dtype=torch.float64)
    mask[0, 0, 0] = float("nan")
    runtime.core.utils.tensor_paste(dst, torch.ones_like(dst), (0, 0), mask)
    expected = torch.full_like(dst, .12345678901234568)
    expected[:, :3, :3] = 0
    torch.testing.assert_close(dst, expected, rtol=0, atol=1e-15)
    # Centre maps exactly to a valid source texel despite a NaN neighbour.
    dst = torch.zeros(1, 5, 5, 3)
    mask = torch.ones(1, 3, 3, 1)
    mask[0, 2, 2] = float("nan")
    runtime.core.utils.tensor_paste(dst, torch.ones_like(dst), (0, 0), mask)
    assert (dst[0, 2, 2] == 1).all() and (dst[0, 4, 4] == 0).all()
