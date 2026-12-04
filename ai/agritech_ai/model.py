"""MobileNetV2 with a new classification head (transfer learning)."""
import torch
from torch import nn
from torchvision import models

IMAGE_SIZE = 224
IMAGENET_MEAN = [0.485, 0.456, 0.406]
IMAGENET_STD = [0.229, 0.224, 0.225]


def build_model(num_classes: int, pretrained: bool = True) -> nn.Module:
    """Load MobileNetV2 and replace its last layer.

    The network has two parts:
      model.features   - the convolutional "backbone" that turns an image into
                         1280 numbers describing what is in it
      model.classifier - Dropout + one Linear layer that turns those numbers
                         into a score per class
    ImageNet has 1000 classes; we swap the Linear layer for one with
    `num_classes` outputs and keep everything the backbone already learned.
    """
    weights = models.MobileNet_V2_Weights.IMAGENET1K_V2 if pretrained else None
    model = models.mobilenet_v2(weights=weights)
    in_features = model.classifier[1].in_features  # 1280
    model.classifier[1] = nn.Linear(in_features, num_classes)
    return model


def freeze_backbone(model: nn.Module) -> None:
    """Phase 1: train only the new head."""
    for parameter in model.features.parameters():
        parameter.requires_grad = False


def unfreeze_last_blocks(model: nn.Module, blocks: int = 4) -> None:
    """Phase 2 (fine-tuning): also train the last few backbone blocks."""
    for block in list(model.features.children())[-blocks:]:
        for parameter in block.parameters():
            parameter.requires_grad = True


def trainable_parameters(model: nn.Module):
    return [p for p in model.parameters() if p.requires_grad]


def get_device() -> torch.device:
    return torch.device("cuda" if torch.cuda.is_available() else "cpu")
