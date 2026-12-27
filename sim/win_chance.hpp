// Generated: each player's strength, fitted on 480,000 positions of games between four
// careful_tuned. Chance of winning = softmax of the four strengths. Rows of GF_STRENGTH:
// captive, in base, then progress 1 to 28; columns: soldiers with him (0, 1, 2).
const double GF_STRENGTH[30][3] = {
    {0.628, 1.143, 1.143},
    {0.000, -0.016, -0.073},
    {0.101, -0.027, -0.084},
    {-0.082, 0.088, 0.118},
    {0.172, 0.098, 0.111},
    {0.118, 0.113, 0.179},
    {0.378, 0.093, 0.037},
    {0.081, 0.170, 0.152},
    {0.120, 0.199, 0.159},
    {0.158, 0.235, 0.205},
    {0.236, 0.444, 0.498},
    {0.282, 0.450, 0.495},
    {0.282, 0.512, 0.564},
    {0.369, 0.484, 0.640},
    {0.388, 0.593, 0.739},
    {0.466, 0.696, 0.822},
    {0.417, 0.743, 0.828},
    {0.639, 1.046, 1.167},
    {0.790, 1.297, 1.419},
    {0.715, 1.368, 1.557},
    {0.735, 1.288, 1.450},
    {0.770, 1.511, 1.504},
    {0.858, 1.571, 1.643},
    {0.816, 1.659, 1.800},
    {1.722, 3.335, 3.523},
    {1.106, 2.738, 3.181},
    {1.018, 2.755, 3.428},
    {0.887, 2.485, 3.185},
    {0.896, 2.743, 3.068},
    {0.959, 2.681, 3.295}};
const double SOLDIER_STRENGTH[9] = {-2.797, -2.380, -1.847, -1.420, -1.033, -0.726, -0.452, -0.215, 0.000};  // soldiers alive
const double TURN_STRENGTH[4] = {0.000, -0.042, -0.078, -0.132};     // turns until he plays
const double BASE_STRENGTH = -0.0479, HOSTAGE_STRENGTH = 0.0270;  // per man in base, per hostage held
