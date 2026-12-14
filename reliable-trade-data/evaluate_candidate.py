"""Check an external answer envelope against one saved packet, never prose truth."""
import argparse
import json
from pathlib import Path

from pipeline import canonical_json
from investigator import validate_answer_envelope


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--packet', required=True, help='JSON containing packet or a raw packet')
    parser.add_argument('--answer', required=True, help='Candidate answer JSON; no API is called')
    args = parser.parse_args()
    raw = json.loads(Path(args.packet).read_text(encoding='utf-8'))
    packet = raw.get('packet', raw)
    answer = json.loads(Path(args.answer).read_text(encoding='utf-8'))
    errors = validate_answer_envelope(packet, answer)
    print(json.dumps({'mechanical_errors': errors, 'mechanically_valid': not errors,
          'semantic_truth': 'NOT_EVALUATED', 'model_invoked': False,
          'requires_human_review': ['unsupported causal claims', 'contradictions', 'omissions']}, indent=2))
    return 1 if errors else 0


if __name__ == '__main__':
    raise SystemExit(main())
