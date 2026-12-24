#!/usr/bin/env python3
"""Build a model workspace from the public tables or a locally licensed panel."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import re
import shutil
from pathlib import Path
import tempfile

import pandas as pd
from build_workspace import model_payload
from verify_release import ROOT, archive_tasks
from stock_backtest import load_stock_panel


def read_case(task_id: str) -> dict:
    legacy = re.fullmatch(r'qmb-([bc])-([0-9a-f]{16})-(numeric-only|semantic)', task_id)
    if legacy is not None:
        group = 'factor-timing' if legacy[1] == 'b' else 'stock-selection'
        view = 'numeric' if legacy[3] == 'numeric-only' else 'described'
        task_id = f'{group}-{legacy[2]}-{view}'
    with (ROOT / 'data/cases.jsonl').open() as records:
        for line in records:
            case = json.loads(line)
            if task_id in {case['task_id'], case['harbor_task_name']}:
                return case
    raise ValueError(f'Unknown task ID {task_id!r}')


def stock_frames(case: dict, panel_path: Path, settings_path: Path) -> dict[str, pd.DataFrame]:
    settings = json.loads(settings_path.read_text())
    raw_names = settings['ordered_features']
    public_names = case['feature_columns']
    if len(raw_names) != len(public_names) or len(set(raw_names)) != len(raw_names):
        raise ValueError(
            f'Supply {len(public_names)} distinct feature names in their desired order'
        )
    if any(
        not isinstance(name, str) or not name or name != name.strip().lower() for name in raw_names
    ):
        raise ValueError(
            'Feature names must match the normalized lower-case column names of the panel'
        )
    origin = pd.Period(case['anchor_month'], freq='M')
    start = origin - case['train_months'] - case['validation_months']
    panel = load_stock_panel(
        panel_path, feature_columns=raw_names, start=str(start), end=str(origin)
    )
    if 'ret_exc_lead1m' not in panel:
        raise ValueError('The local panel must provide ret_exc_lead1m for historical labels')
    observed = panel['eom'].dt.to_period('M')
    valid_start = origin - case['validation_months']
    splits = {
        'train': (observed.ge(start) & observed.lt(valid_start), case['train_months']),
        'validation': (observed.ge(valid_start) & observed.lt(origin), case['validation_months']),
        'predict': (observed.eq(origin), 1),
    }
    observed_ids = sorted(panel['id'].unique())
    identifiers = settings.get('masked_identifiers')
    if identifiers is None:
        width = max(6, len(str(len(observed_ids))))
        identifiers = {ident: f'I{i:0{width}d}' for i, ident in enumerate(observed_ids, 1)}
    selected_ids = [identifiers.get(ident) for ident in observed_ids]
    if any(not isinstance(x, str) or not x for x in selected_ids) or len(set(selected_ids)) != len(
        selected_ids
    ):
        raise ValueError('The optional ID map must provide one distinct mask for each observed ID')

    frames = {}
    for split, (where, month_count) in splits.items():
        is_history = split != 'predict'
        columns = ['id', 'eom', *raw_names] + (['ret_exc_lead1m'] if is_history else [])
        frame = panel.loc[where, columns].copy()
        if is_history:
            frame = frame.dropna(subset=['ret_exc_lead1m'])
        if frame.empty or frame['eom'].dt.to_period('M').nunique() != month_count:
            raise ValueError(f'The local panel does not cover every required {split} month')
        frame['id'] = frame['id'].map(identifiers).astype('string')
        frame['time_key'] = (
            frame['eom'].dt.to_period('M').map(lambda p: f't-{origin.ordinal - p.ordinal}')
        )
        frame = frame.rename(columns=dict(zip(raw_names, public_names, strict=True)))
        if is_history:
            frame = frame.rename(columns={'ret_exc_lead1m': 'label'})
        ordered = ['id', 'time_key', *public_names] + (['label'] if is_history else [])
        frames[split] = frame[ordered].reset_index(drop=True)
    return frames


def write_artifact(directory: Path, split: str, frame: pd.DataFrame) -> dict:
    name = f'artifacts/{split}.parquet'
    path = directory / name
    frame.to_parquet(path, index=False, engine='pyarrow', compression='zstd')
    with path.open('rb') as f:
        checksum = sha256(f.read()).hexdigest()
    return {
        'path': name,
        'format': 'parquet',
        'rows': len(frame),
        'bytes': path.stat().st_size,
        'sha256': checksum,
        'columns': frame.columns.tolist(),
    }


def materialize(
    task_id: str, output: Path, stock_panel: Path | None = None, stock_settings: Path | None = None
) -> None:
    case = read_case(task_id)
    output = output.resolve()
    if output.is_relative_to(ROOT):
        raise ValueError('Choose a workspace directory outside the versioned dataset folder')
    if output.exists():
        raise FileExistsError(output)
    factor_case = case['has_downloadable_historical_inputs']
    if factor_case and (stock_panel is not None or stock_settings is not None):
        raise ValueError('Local stock inputs apply only to stock-level tasks')
    if not factor_case and (stock_panel is None or stock_settings is None):
        raise ValueError(
            'Stock-level tasks require an authorized local panel and a feature-order JSON file'
        )

    payload = model_payload(case)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.qmb-case-', dir=output.parent) as temp:
        workspace = Path(temp) / 'workspace'
        data = workspace / 'data'
        data.mkdir(parents=True)
        if factor_case:
            archive_tasks(Path(temp), case['harbor_task_name'])
            original = (
                Path(temp) / case['archive_task_path'] / 'environment/public/data/payload.json'
            )
            payload = json.loads(original.read_text())
        else:
            (data / 'artifacts').mkdir()
            frames = stock_frames(case, stock_panel, stock_settings)
            for split in ('train', 'validation'):
                payload[split] = {
                    'rows': [],
                    'artifact': write_artifact(data, split, frames[split]),
                }
            payload['predict']['artifact'] = write_artifact(data, 'predict', frames['predict'])
            payload['artifact_root'] = '.'
        (data / 'payload.json').write_text(
            json.dumps(payload, ensure_ascii=False, allow_nan=False) + '\n'
        )
        shutil.copyfile(ROOT / case['instruction_path'], workspace / 'instruction.md')
        workspace.rename(output)


def prepare_harbor(
    task_id: str, output: Path, stock_panel: Path | None, stock_settings: Path | None
) -> None:
    case = read_case(task_id)
    output = output.resolve()
    if output.is_relative_to(ROOT):
        raise ValueError('Choose a Harbor directory outside the versioned dataset folder')
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.qmb-harbor-', dir=output.parent) as temp:
        home = Path(temp)
        archive_tasks(home, case['harbor_task_name'])
        restored = home / case['archive_task_path']
        if stock_panel is not None or stock_settings is not None:
            workspace = home / 'workspace'
            materialize(task_id, workspace, stock_panel, stock_settings)
            shutil.copytree(
                workspace / 'data', restored / 'environment/public/data', dirs_exist_ok=True
            )
        restored.rename(output)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--task', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--stock-panel', type=Path)
    parser.add_argument('--stock-settings', type=Path)
    parser.add_argument(
        '--harbor', action='store_true', help='Write a complete Harbor task directory'
    )
    args = parser.parse_args()
    prepare = prepare_harbor if args.harbor else materialize
    prepare(args.task, args.output, args.stock_panel, args.stock_settings)
    print(args.output.resolve())


if __name__ == '__main__':
    main()
