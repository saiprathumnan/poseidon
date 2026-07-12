import sys
sys.path.append(r"e:\hydris AI datacraft\poseidon")
from analytics.forecast import scenario_outlook
try:
    print("Running prediction...")
    res = scenario_outlook()
    print("Success")
except Exception as e:
    import traceback
    traceback.print_exc()
