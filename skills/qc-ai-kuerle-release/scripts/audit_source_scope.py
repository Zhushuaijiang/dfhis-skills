#!/usr/bin/env python3
"""Read-only source configuration checks; never reads patient documents."""
import argparse
import asyncio
import json
import os
from pathlib import Path

os.environ.update(dict(item.split('=', 1) for item in Path('/proc/1/environ').read_text().split('\0') if '=' in item))
from sqlalchemy import func, select
from app.core.database import AsyncSessionLocal
from app.models.role import Role
from app.models.ai_medical_record_template import AiMedicalRecordTemplate as Template
from app.models.ai_medical_record_template import AiRecordTemplateDataSource as Source
from app.services.medical_record_generation_service import MedicalRecordGenerationService


def assignments(values, converter):
    result = {}
    for value in values:
        key, separator, raw = value.rpartition('=')
        if not separator or not key.strip() or not raw.strip():
            raise ValueError('Expected <doc_type>=<value>: ' + value)
        result[key.strip()] = converter(raw.strip())
    return result


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--hospital', default=os.environ.get('ASSISTANT_CLINICAL_HOSPITAL_ID', 'XJ-KUERLE-YGT'))
    parser.add_argument('--max-count', type=int, default=100)
    parser.add_argument('--expect-count', action='append', default=[])
    parser.add_argument('--require-code', action='append', default=[])
    args = parser.parse_args()
    expected = assignments(args.expect_count, lambda value: int(value))
    required = assignments(args.require_code, str)
    async with AsyncSessionLocal() as db:
        overbroad = (await db.execute(select(Template.doc_type, func.count(Source.id))
            .join(Source, Source.template_id == Template.id)
            .where(Template.hospital_id == args.hospital, Template.status == 1)
            .group_by(Template.doc_type).having(func.count(Source.id) > args.max_count)
            .order_by(Template.doc_type))).all()
        if overbroad:
            print(json.dumps({'status': 'overbroad', 'items': [
                {'docType': row[0], 'sourceCount': row[1]} for row in overbroad], 'patientDataRead': False}, ensure_ascii=False))
            raise SystemExit(2)
        service = MedicalRecordGenerationService(db)
        checked = []
        for doc_type, count in expected.items():
            options = await service.get_source_options(doc_type, hospital_id=args.hospital)
            actual = len(options['data_sources'])
            if actual != count:
                raise ValueError(f'{doc_type}: expected {count}, actual {actual}')
            checked.append({'docType': doc_type, 'sourceCount': actual})
        for doc_type, code in required.items():
            options = await service.get_source_options(doc_type, hospital_id=args.hospital)
            codes = {row['source_doc_type'] for row in options['data_sources']}
            if code not in codes:
                raise ValueError(f'{doc_type}: required target code missing: {code}')
            checked.append({'docType': doc_type, 'requiredCode': code})
        print(json.dumps({'status': 'ok', 'overbroadTemplateCount': 0,
            'checked': checked, 'patientDataRead': False}, ensure_ascii=False))


if __name__ == '__main__':
    asyncio.run(main())
