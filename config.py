
# Solar PV Digital Twin Configuration

MODEL_NAME = "Canadian Solar CS5P-220M"

# Educational example panel rated power
PANEL_RATED_POWER_W = 220.0

# De Soto reference parameters
MODEL_PARAMS = {

    "alpha_sc": 0.004539,
    "a_ref": 2.6373,

    "I_L_ref": 5.114,
    "I_o_ref": 8.196e-10,

    "R_s": 1.065,
    "R_sh_ref": 381.68,

    "EgRef": 1.121,
    "dEgdT": -0.0002677,

    "irrad_ref": 1000,
    "temp_ref": 25
}

# Fault detection configuration
FAULT_THRESHOLD = 15.0

# Simulation configuration
DEFAULT_LOSS_FACTOR = 0.08
