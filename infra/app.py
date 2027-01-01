#!/usr/bin/env python3

import aws_cdk as cdk
from stacks.control_plane import ControlPlaneStack

app = cdk.App()
ControlPlaneStack(app, "BirdCageControlPlane")
app.synth()
