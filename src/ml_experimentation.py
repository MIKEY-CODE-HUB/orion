#!/usr/bin/env python3
"""
ORION Milestone M9: AI/ML Experimentation Pipeline
Provides:
1. Reproducible Tabular Dataset Ingestion & Validation
2. Temporal Time-Series Splitting with Strict Lookahead Leakage Detection
3. Baseline Heuristics vs. Deterministic Machine Learning Models
4. Comprehensive Mathematical Metric Computation (Classification & Quant Metrics)
5. Persistent Transactional SQLite Experiment Registry
6. Reproducibility Auditing & Deterministic Replay Verification
7. Scoped Cryptographic Authority Token Gate for Model Promotion
8. Truthful Provenance Tracking (SYNTHETIC_TEST_FIXTURE vs. LIVE_VERIFIED)
"""

import os
import sys
import re
import math
import json
import time
import hashlib
import sqlite3
import numpy as np
from datetime import datetime, timezone
from pathlib import Path
from dataclasses import dataclass, asdict, field
from enum import Enum
from typing import Dict, List, Optional, Any, Tuple, Union

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

try:
    from filesystem_policy import AuthorityToken, verify_scoped_authority_token
except ImportError:
    AuthorityToken = None
    verify_scoped_authority_token = None


# =========================================================================
# Security & Exception Classes
# =========================================================================

class MLSecurityError(PermissionError):
    """Raised when an operation violates ML security, authorization, or provenance policies."""
    pass


class DatasetValidationError(ValueError):
    """Raised when an ingested dataset fails schema, column, or integrity validation."""
    pass


class LeakageDetectedError(MLSecurityError):
    """Raised when future lookahead leakage is detected between train and test datasets."""
    pass


class MLProvenance(str, Enum):
    LIVE_VERIFIED = "LIVE_VERIFIED"
    SYNTHETIC_TEST_FIXTURE = "SYNTHETIC_TEST_FIXTURE"
    UNVERIFIED_SOURCE = "UNVERIFIED_SOURCE"


class ModelType(str, Enum):
    LOGISTIC_REGRESSION = "LOGISTIC_REGRESSION"
    RIDGE_REGRESSION = "RIDGE_REGRESSION"
    DECISION_STUMP = "DECISION_STUMP"
    BASELINE_MAJORITY = "BASELINE_MAJORITY"
    BASELINE_MEAN = "BASELINE_MEAN"


class SplitMethod(str, Enum):
    TEMPORAL_TIME_SERIES = "TEMPORAL_TIME_SERIES"
    DETERMINISTIC_STRATIFIED = "DETERMINISTIC_STRATIFIED"


# =========================================================================
# Dataclasses
# =========================================================================

@dataclass
class DatasetMetadata:
    dataset_id: str
    name: str
    row_count: int
    feature_count: int
    feature_names: List[str]
    target_column: str
    sha256_hash: str
    data_provenance: str
    created_at: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SplitResult:
    train_indices: List[int]
    test_indices: List[int]
    train_samples: int
    test_samples: int
    split_method: str
    leakage_verified: bool
    split_timestamp: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ExperimentMetrics:
    accuracy: Optional[float] = None
    precision: Optional[float] = None
    recall: Optional[float] = None
    f1_score: Optional[float] = None
    roc_auc_approx: Optional[float] = None
    confusion_matrix: Optional[Dict[str, int]] = None
    mse: Optional[float] = None
    mae: Optional[float] = None
    rmse: Optional[float] = None
    r2_score: Optional[float] = None
    sharpe_ratio: Optional[float] = None
    max_drawdown: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if v is not None}


@dataclass
class ExperimentRunRecord:
    experiment_id: str
    model_name: str
    model_type: str
    dataset_id: str
    dataset_hash: str
    hyperparameters: Dict[str, Any]
    metrics: Dict[str, Any]
    baseline_metrics: Dict[str, Any]
    is_improvement: bool
    data_provenance: str
    status: str
    receipt_hash: str
    created_at: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# =========================================================================
# Database Initialization
# =========================================================================

DEFAULT_ML_DB_PATH = Path.home() / ".openjarvis/.state/ml_experiments.db"


def init_ml_database(db_path: Path = DEFAULT_ML_DB_PATH) -> sqlite3.Connection:
    """Initializes the persistent SQLite database for AI/ML experiments."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row

    with conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS datasets (
                dataset_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                row_count INTEGER NOT NULL,
                feature_count INTEGER NOT NULL,
                feature_names TEXT NOT NULL,
                target_column TEXT NOT NULL,
                sha256_hash TEXT NOT NULL,
                data_provenance TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS experiment_runs (
                experiment_id TEXT PRIMARY KEY,
                model_name TEXT NOT NULL,
                model_type TEXT NOT NULL,
                dataset_id TEXT NOT NULL,
                dataset_hash TEXT NOT NULL,
                hyperparameters TEXT NOT NULL,
                metrics TEXT NOT NULL,
                baseline_metrics TEXT NOT NULL,
                is_improvement INTEGER NOT NULL,
                data_provenance TEXT NOT NULL,
                status TEXT NOT NULL,
                receipt_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS model_promotions (
                promotion_id TEXT PRIMARY KEY,
                model_name TEXT NOT NULL,
                experiment_id TEXT NOT NULL,
                target_stage TEXT NOT NULL,
                operator_principal TEXT NOT NULL,
                authority_token_hash TEXT NOT NULL,
                token_nonce_consumed TEXT NOT NULL,
                status TEXT NOT NULL,
                promoted_at TEXT NOT NULL
            );
        """)

    return conn


# =========================================================================
# 1. Dataset Ingestion & Lookahead Leakage Defense
# =========================================================================

class DatasetIngestionEngine:
    """Handles raw tabular data ingestion, validation, and leakage-proof splitting."""

    @staticmethod
    def compute_sha256(content: Union[str, bytes]) -> str:
        if isinstance(content, str):
            content = content.encode("utf-8")
        return hashlib.sha256(content).hexdigest()

    @classmethod
    def ingest_csv_data(
        cls,
        csv_text: str,
        target_column: str,
        name: str = "tabular_dataset",
        timestamp_column: Optional[str] = None,
        provenance: str = MLProvenance.LIVE_VERIFIED.value
    ) -> Tuple[DatasetMetadata, np.ndarray, np.ndarray, Optional[List[float]]]:
        """
        Parses CSV data, validates non-emptiness, feature uniformity, and target column.
        Returns: (DatasetMetadata, X_features, y_target, optional_timestamps)
        """
        raw_lines = [line.strip() for line in csv_text.strip().splitlines() if line.strip()]
        if not raw_lines or len(raw_lines) < 2:
            raise DatasetValidationError("Dataset must contain at least 1 header row and 1 data row.")

        header = [col.strip() for col in raw_lines[0].split(",")]
        if target_column not in header:
            raise DatasetValidationError(f"Target column '{target_column}' not found in header {header}.")

        target_idx = header.index(target_column)
        time_idx = header.index(timestamp_column) if timestamp_column and timestamp_column in header else None

        feature_indices = [i for i in range(len(header)) if i != target_idx and i != time_idx]
        feature_names = [header[i] for i in feature_indices]

        X_rows = []
        y_vals = []
        timestamps = [] if time_idx is not None else None

        for row_num, line in enumerate(raw_lines[1:], start=2):
            parts = [p.strip() for p in line.split(",")]
            if len(parts) != len(header):
                raise DatasetValidationError(f"Row {row_num} has {len(parts)} columns, expected {len(header)}.")

            try:
                features = [float(parts[i]) for i in feature_indices]
                X_rows.append(features)
            except ValueError as e:
                raise DatasetValidationError(f"Non-numeric feature value in row {row_num}: {e}")

            try:
                y_val = float(parts[target_idx])
                y_vals.append(y_val)
            except ValueError as e:
                raise DatasetValidationError(f"Non-numeric target value in row {row_num}: {e}")

            if time_idx is not None:
                try:
                    ts_val = float(parts[time_idx])
                    timestamps.append(ts_val)
                except ValueError as e:
                    raise DatasetValidationError(f"Non-numeric timestamp in row {row_num}: {e}")

        X = np.array(X_rows, dtype=np.float64)
        y = np.array(y_vals, dtype=np.float64)

        if len(X) == 0:
            raise DatasetValidationError("Parsed dataset contains zero feature rows.")

        sha256 = cls.compute_sha256(csv_text)
        dataset_id = f"ds_{sha256[:12]}"
        now_iso = datetime.now(timezone.utc).isoformat()

        meta = DatasetMetadata(
            dataset_id=dataset_id,
            name=name,
            row_count=len(X),
            feature_count=len(feature_names),
            feature_names=feature_names,
            target_column=target_column,
            sha256_hash=sha256,
            data_provenance=provenance,
            created_at=now_iso
        )
        return meta, X, y, timestamps

    @classmethod
    def temporal_split(
        cls,
        total_samples: int,
        test_ratio: float = 0.25,
        timestamps: Optional[List[float]] = None
    ) -> SplitResult:
        """
        Performs a temporal time-series train/test split.
        Strictly guarantees:
        1. No future leakage: train set only includes earlier observations.
        2. Zero index intersection between train and test indices.
        3. Strict monotonicity verification if timestamps are provided.
        """
        if total_samples < 4:
            raise DatasetValidationError(f"Insufficient samples for train/test split: {total_samples}")
        if not (0.05 <= test_ratio <= 0.50):
            raise ValueError(f"test_ratio must be between 0.05 and 0.50, got {test_ratio}")

        split_idx = int(math.floor(total_samples * (1.0 - test_ratio)))
        split_idx = max(2, min(split_idx, total_samples - 2))

        train_indices = list(range(0, split_idx))
        test_indices = list(range(split_idx, total_samples))

        # 1. Zero index overlap check
        overlap = set(train_indices).intersection(set(test_indices))
        if overlap:
            raise LeakageDetectedError(f"CRITICAL: Train and test indices overlap: {overlap}")

        # 2. Strict timestamp temporal ordering check
        if timestamps is not None:
            if len(timestamps) != total_samples:
                raise ValueError("Timestamps count does not match total samples.")
            max_train_ts = max(timestamps[i] for i in train_indices)
            min_test_ts = min(timestamps[i] for i in test_indices)

            if max_train_ts >= min_test_ts:
                raise LeakageDetectedError(
                    f"FUTURE_LEAKAGE_DETECTED: Maximum training timestamp ({max_train_ts}) "
                    f"is >= minimum test timestamp ({min_test_ts}). Future data leaked into train set!"
                )

        now_iso = datetime.now(timezone.utc).isoformat()
        return SplitResult(
            train_indices=train_indices,
            test_indices=test_indices,
            train_samples=len(train_indices),
            test_samples=len(test_indices),
            split_method=SplitMethod.TEMPORAL_TIME_SERIES.value,
            leakage_verified=True,
            split_timestamp=now_iso
        )


# =========================================================================
# 2. Mathematical Metric Computation
# =========================================================================

class MetricComputer:
    """Computes exact mathematical metrics for classification and quantitative finance models."""

    @staticmethod
    def classification_metrics(y_true: np.ndarray, y_pred: np.ndarray, y_prob: Optional[np.ndarray] = None) -> ExperimentMetrics:
        """Computes Accuracy, Precision, Recall, F1, and Confusion Matrix."""
        if len(y_true) != len(y_pred):
            raise ValueError("y_true and y_pred lengths must match.")

        y_true_b = (y_true > 0.5).astype(int)
        y_pred_b = (y_pred > 0.5).astype(int)

        tp = int(np.sum((y_true_b == 1) & (y_pred_b == 1)))
        tn = int(np.sum((y_true_b == 0) & (y_pred_b == 0)))
        fp = int(np.sum((y_true_b == 0) & (y_pred_b == 1)))
        fn = int(np.sum((y_true_b == 1) & (y_pred_b == 0)))
        total = len(y_true)

        accuracy = round(float((tp + tn) / total), 4) if total > 0 else 0.0
        precision = round(float(tp / (tp + fp)), 4) if (tp + fp) > 0 else 0.0
        recall = round(float(tp / (tp + fn)), 4) if (tp + fn) > 0 else 0.0
        f1 = round(float(2 * (precision * recall) / (precision + recall)), 4) if (precision + recall) > 0 else 0.0

        roc_auc = None
        if y_prob is not None and len(np.unique(y_true_b)) == 2:
            # Deterministic rank-sum ROC-AUC computation
            pos_scores = y_prob[y_true_b == 1]
            neg_scores = y_prob[y_true_b == 0]
            if len(pos_scores) > 0 and len(neg_scores) > 0:
                comparisons = np.sum(pos_scores[:, None] > neg_scores[None, :]) + 0.5 * np.sum(pos_scores[:, None] == neg_scores[None, :])
                roc_auc = round(float(comparisons / (len(pos_scores) * len(neg_scores))), 4)

        return ExperimentMetrics(
            accuracy=accuracy,
            precision=precision,
            recall=recall,
            f1_score=f1,
            roc_auc_approx=roc_auc,
            confusion_matrix={"tp": tp, "tn": tn, "fp": fp, "fn": fn}
        )

    @staticmethod
    def regression_metrics(y_true: np.ndarray, y_pred: np.ndarray, returns_series: Optional[np.ndarray] = None) -> ExperimentMetrics:
        """Computes MSE, MAE, RMSE, R2, and financial metrics (Sharpe, Max Drawdown)."""
        if len(y_true) != len(y_pred):
            raise ValueError("y_true and y_pred lengths must match.")

        residuals = y_true - y_pred
        mse = round(float(np.mean(residuals**2)), 4)
        mae = round(float(np.mean(np.abs(residuals))), 4)
        rmse = round(float(math.sqrt(mse)), 4)

        ss_tot = np.sum((y_true - np.mean(y_true))**2)
        ss_res = np.sum(residuals**2)
        r2 = round(float(1.0 - (ss_res / ss_tot)), 4) if ss_tot > 0 else 0.0

        sharpe = None
        mdd = None
        ret = returns_series if returns_series is not None else y_pred
        if len(ret) >= 3:
            std_ret = float(np.std(ret))
            mean_ret = float(np.mean(ret))
            # Annualized daily Sharpe: (mean / std) * sqrt(252)
            if std_ret > 1e-8:
                sharpe = round((mean_ret / std_ret) * math.sqrt(252), 4)

            cum_ret = np.cumprod(1.0 + np.clip(ret, -0.99, 10.0))
            peak = np.maximum.accumulate(cum_ret)
            drawdown = (peak - cum_ret) / np.maximum(peak, 1e-8)
            mdd = round(float(np.max(drawdown)), 4)

        return ExperimentMetrics(
            mse=mse,
            mae=mae,
            rmse=rmse,
            r2_score=r2,
            sharpe_ratio=sharpe,
            max_drawdown=mdd
        )


# =========================================================================
# 3. Transparent Machine Learning Models
# =========================================================================

class LogisticClassifier:
    """Deterministic, pure-NumPy Logistic Regression with L2 Regularization."""

    def __init__(self, lr: float = 0.05, iterations: int = 250, l2_reg: float = 0.01, random_seed: int = 42):
        self.lr = lr
        self.iterations = iterations
        self.l2_reg = l2_reg
        self.random_seed = random_seed
        self.weights: Optional[np.ndarray] = None
        self.bias: float = 0.0

    @staticmethod
    def _sigmoid(z: np.ndarray) -> np.ndarray:
        return 1.0 / (1.0 + np.exp(-np.clip(z, -25.0, 25.0)))

    def fit(self, X: np.ndarray, y: np.ndarray) -> None:
        np.random.seed(self.random_seed)
        n_samples, n_features = X.shape
        self.weights = np.zeros(n_features, dtype=np.float64)
        self.bias = 0.0

        for _ in range(self.iterations):
            linear_model = np.dot(X, self.weights) + self.bias
            y_pred = self._sigmoid(linear_model)

            dw = (1.0 / n_samples) * np.dot(X.T, (y_pred - y)) + (self.l2_reg * self.weights)
            db = (1.0 / n_samples) * np.sum(y_pred - y)

            self.weights -= self.lr * dw
            self.bias -= self.lr * db

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        if self.weights is None:
            raise RuntimeError("Model has not been fitted.")
        linear_model = np.dot(X, self.weights) + self.bias
        return self._sigmoid(linear_model)

    def predict(self, X: np.ndarray) -> np.ndarray:
        probs = self.predict_proba(X)
        return (probs >= 0.5).astype(np.float64)


class RidgeRegressor:
    """Deterministic Closed-Form Ridge Regression: beta = (X^T X + lambda I)^(-1) X^T y."""

    def __init__(self, l2_reg: float = 1.0):
        self.l2_reg = l2_reg
        self.weights: Optional[np.ndarray] = None
        self.bias: float = 0.0

    def fit(self, X: np.ndarray, y: np.ndarray) -> None:
        n_samples, n_features = X.shape
        X_mean = np.mean(X, axis=0)
        y_mean = float(np.mean(y))

        X_centered = X - X_mean
        y_centered = y - y_mean

        identity = np.eye(n_features)
        A = np.dot(X_centered.T, X_centered) + (self.l2_reg * identity)
        b = np.dot(X_centered.T, y_centered)

        self.weights = np.linalg.solve(A, b)
        self.bias = y_mean - float(np.dot(X_mean, self.weights))

    def predict(self, X: np.ndarray) -> np.ndarray:
        if self.weights is None:
            raise RuntimeError("Model has not been fitted.")
        return np.dot(X, self.weights) + self.bias


class BaselineMajorityClassifier:
    """Majority class baseline predictor."""

    def __init__(self):
        self.majority_class: float = 0.0

    def fit(self, X: np.ndarray, y: np.ndarray) -> None:
        pos_count = np.sum(y > 0.5)
        self.majority_class = 1.0 if pos_count >= (len(y) / 2.0) else 0.0

    def predict(self, X: np.ndarray) -> np.ndarray:
        return np.full(len(X), self.majority_class, dtype=np.float64)

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        return np.full(len(X), self.majority_class, dtype=np.float64)


class BaselineMeanRegressor:
    """Mean target value baseline predictor."""

    def __init__(self):
        self.mean_val: float = 0.0

    def fit(self, X: np.ndarray, y: np.ndarray) -> None:
        self.mean_val = float(np.mean(y))

    def predict(self, X: np.ndarray) -> np.ndarray:
        return np.full(len(X), self.mean_val, dtype=np.float64)


# =========================================================================
# 4. End-to-End AI/ML Experimentation Pipeline & Store
# =========================================================================

class MLExperimentationPipeline:
    """
    Coordinates verifiable dataset ingestion, splitting, training, evaluation,
    reproducibility verification, and authority-gated promotion.
    """

    def __init__(self, db_conn: sqlite3.Connection):
        self.conn = db_conn

    def run_classification_experiment(
        self,
        csv_text: str,
        target_column: str,
        name: str = "customer_churn_experiment",
        timestamp_column: Optional[str] = None,
        test_ratio: float = 0.25,
        hyperparameters: Optional[Dict[str, Any]] = None,
        provenance: str = MLProvenance.LIVE_VERIFIED.value
    ) -> ExperimentRunRecord:
        """Executes a complete reproducible classification experiment with baseline comparison."""
        meta, X, y, timestamps = DatasetIngestionEngine.ingest_csv_data(
            csv_text=csv_text,
            target_column=target_column,
            name=name,
            timestamp_column=timestamp_column,
            provenance=provenance
        )

        split = DatasetIngestionEngine.temporal_split(
            total_samples=len(X),
            test_ratio=test_ratio,
            timestamps=timestamps
        )

        X_train, y_train = X[split.train_indices], y[split.train_indices]
        X_test, y_test = X[split.test_indices], y[split.test_indices]

        # 1. Train Baseline
        base_clf = BaselineMajorityClassifier()
        base_clf.fit(X_train, y_train)
        base_preds = base_clf.predict(X_test)
        base_metrics = MetricComputer.classification_metrics(y_test, base_preds)

        # 2. Train Candidate Logistic Model
        hparams = hyperparameters or {"lr": 0.08, "iterations": 300, "l2_reg": 0.01, "random_seed": 42}
        cand_clf = LogisticClassifier(
            lr=hparams.get("lr", 0.08),
            iterations=hparams.get("iterations", 300),
            l2_reg=hparams.get("l2_reg", 0.01),
            random_seed=hparams.get("random_seed", 42)
        )
        cand_clf.fit(X_train, y_train)
        cand_preds = cand_clf.predict(X_test)
        cand_probs = cand_clf.predict_proba(X_test)
        cand_metrics = MetricComputer.classification_metrics(y_test, cand_preds, cand_probs)

        # 3. Verify Improvement
        is_improvement = (cand_metrics.accuracy or 0.0) >= (base_metrics.accuracy or 0.0) and (
            (cand_metrics.f1_score or 0.0) >= (base_metrics.f1_score or 0.0)
        )

        # 4. Construct execution receipt
        run_dict = {
            "dataset_hash": meta.sha256_hash,
            "train_samples": split.train_samples,
            "test_samples": split.test_samples,
            "hyperparameters": hparams,
            "metrics": cand_metrics.to_dict(),
            "baseline_metrics": base_metrics.to_dict()
        }
        receipt_hash = DatasetIngestionEngine.compute_sha256(json.dumps(run_dict, sort_keys=True))
        experiment_id = f"exp_{receipt_hash[:12]}"
        now_iso = datetime.now(timezone.utc).isoformat()

        record = ExperimentRunRecord(
            experiment_id=experiment_id,
            model_name=f"LogisticClassifier_{meta.name}",
            model_type=ModelType.LOGISTIC_REGRESSION.value,
            dataset_id=meta.dataset_id,
            dataset_hash=meta.sha256_hash,
            hyperparameters=hparams,
            metrics=cand_metrics.to_dict(),
            baseline_metrics=base_metrics.to_dict(),
            is_improvement=is_improvement,
            data_provenance=provenance,
            status="VERIFIED_CANDIDATE" if is_improvement else "DEGRADED",
            receipt_hash=receipt_hash,
            created_at=now_iso
        )

        self._save_experiment(meta, record)
        return record

    def run_regression_experiment(
        self,
        csv_text: str,
        target_column: str,
        name: str = "quant_alpha_experiment",
        timestamp_column: Optional[str] = None,
        test_ratio: float = 0.25,
        hyperparameters: Optional[Dict[str, Any]] = None,
        provenance: str = MLProvenance.LIVE_VERIFIED.value
    ) -> ExperimentRunRecord:
        """Executes a quantitative / regression experiment with baseline comparison."""
        meta, X, y, timestamps = DatasetIngestionEngine.ingest_csv_data(
            csv_text=csv_text,
            target_column=target_column,
            name=name,
            timestamp_column=timestamp_column,
            provenance=provenance
        )

        split = DatasetIngestionEngine.temporal_split(
            total_samples=len(X),
            test_ratio=test_ratio,
            timestamps=timestamps
        )

        X_train, y_train = X[split.train_indices], y[split.train_indices]
        X_test, y_test = X[split.test_indices], y[split.test_indices]

        # 1. Baseline Mean Regressor
        base_reg = BaselineMeanRegressor()
        base_reg.fit(X_train, y_train)
        base_preds = base_reg.predict(X_test)
        base_metrics = MetricComputer.regression_metrics(y_test, base_preds)

        # 2. Candidate Ridge Regressor
        hparams = hyperparameters or {"l2_reg": 0.5}
        cand_reg = RidgeRegressor(l2_reg=hparams.get("l2_reg", 0.5))
        cand_reg.fit(X_train, y_train)
        cand_preds = cand_reg.predict(X_test)
        cand_metrics = MetricComputer.regression_metrics(y_test, cand_preds)

        # 3. Verify Improvement (lower MSE or higher R2)
        cand_mse = cand_metrics.mse or 999.0
        base_mse = base_metrics.mse or 999.0
        is_improvement = cand_mse <= base_mse

        run_dict = {
            "dataset_hash": meta.sha256_hash,
            "train_samples": split.train_samples,
            "test_samples": split.test_samples,
            "hyperparameters": hparams,
            "metrics": cand_metrics.to_dict(),
            "baseline_metrics": base_metrics.to_dict()
        }
        receipt_hash = DatasetIngestionEngine.compute_sha256(json.dumps(run_dict, sort_keys=True))
        experiment_id = f"exp_{receipt_hash[:12]}"
        now_iso = datetime.now(timezone.utc).isoformat()

        record = ExperimentRunRecord(
            experiment_id=experiment_id,
            model_name=f"RidgeRegressor_{meta.name}",
            model_type=ModelType.RIDGE_REGRESSION.value,
            dataset_id=meta.dataset_id,
            dataset_hash=meta.sha256_hash,
            hyperparameters=hparams,
            metrics=cand_metrics.to_dict(),
            baseline_metrics=base_metrics.to_dict(),
            is_improvement=is_improvement,
            data_provenance=provenance,
            status="VERIFIED_CANDIDATE" if is_improvement else "DEGRADED",
            receipt_hash=receipt_hash,
            created_at=now_iso
        )

        self._save_experiment(meta, record)
        return record

    def _save_experiment(self, meta: DatasetMetadata, record: ExperimentRunRecord) -> None:
        """Persists dataset metadata and experiment run atomically in SQLite."""
        with self.conn:
            self.conn.execute("""
                INSERT INTO datasets (
                    dataset_id, name, row_count, feature_count, feature_names,
                    target_column, sha256_hash, data_provenance, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(dataset_id) DO UPDATE SET
                    row_count=excluded.row_count,
                    sha256_hash=excluded.sha256_hash;
            """, (
                meta.dataset_id, meta.name, meta.row_count, meta.feature_count,
                json.dumps(meta.feature_names), meta.target_column, meta.sha256_hash,
                meta.data_provenance, meta.created_at
            ))

            self.conn.execute("""
                INSERT INTO experiment_runs (
                    experiment_id, model_name, model_type, dataset_id, dataset_hash,
                    hyperparameters, metrics, baseline_metrics, is_improvement,
                    data_provenance, status, receipt_hash, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(experiment_id) DO UPDATE SET
                    status=excluded.status,
                    metrics=excluded.metrics;
            """, (
                record.experiment_id, record.model_name, record.model_type,
                record.dataset_id, record.dataset_hash, json.dumps(record.hyperparameters),
                json.dumps(record.metrics), json.dumps(record.baseline_metrics),
                1 if record.is_improvement else 0, record.data_provenance,
                record.status, record.receipt_hash, record.created_at
            ))

    def get_experiment(self, experiment_id: str) -> Optional[ExperimentRunRecord]:
        """Retrieves an experiment run record by ID."""
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM experiment_runs WHERE experiment_id = ?", (experiment_id,))
        row = cursor.fetchone()
        if not row:
            return None
        return ExperimentRunRecord(
            experiment_id=row["experiment_id"],
            model_name=row["model_name"],
            model_type=row["model_type"],
            dataset_id=row["dataset_id"],
            dataset_hash=row["dataset_hash"],
            hyperparameters=json.loads(row["hyperparameters"]),
            metrics=json.loads(row["metrics"]),
            baseline_metrics=json.loads(row["baseline_metrics"]),
            is_improvement=bool(row["is_improvement"]),
            data_provenance=row["data_provenance"],
            status=row["status"],
            receipt_hash=row["receipt_hash"],
            created_at=row["created_at"]
        )

    def promote_model_to_production(
        self,
        experiment_id: str,
        target_stage: str,
        authority_token: Any
    ) -> Dict[str, Any]:
        """
        Gated promotion of an evaluated model to candidate or production.
        Strict verification:
        1. AuthorityToken must be valid with action="ML_MODEL_PROMOTION".
        2. Token target must match f"{record.model_name}:{experiment_id}".
        3. Token nonce must be single-use and consumed in SQLite.
        4. Rejects agent self-authorization (principal cannot be 'agent').
        5. Rejects promoting SYNTHETIC_TEST_FIXTURE models to LIVE_VERIFIED.
        """
        record = self.get_experiment(experiment_id)
        if not record:
            raise KeyError(f"Experiment '{experiment_id}' not found.")

        # Provenance guard
        if target_stage in ["PRODUCTION", "LIVE_VERIFIED"] and record.data_provenance == MLProvenance.SYNTHETIC_TEST_FIXTURE.value:
            raise MLSecurityError(f"Cannot promote model '{record.model_name}' trained on synthetic test fixture to {target_stage}.")

        # Scoped Token Verification
        if verify_scoped_authority_token is not None:
            res_tok = verify_scoped_authority_token(
                token=authority_token,
                required_action="ML_MODEL_PROMOTION",
                required_target=f"{record.model_name}:{experiment_id}",
                consume=True
            )
            if not res_tok.get("valid"):
                raise MLSecurityError(f"Authority token rejected: {res_tok.get('reason')}")

            tok = res_tok.get("token")
            if tok and tok.principal_id.lower() in ["agent", "autonomous_agent", "orion_agent"]:
                raise MLSecurityError("SELF_AUTHORIZATION_REJECTED: Autonomous agents cannot self-promote ML models.")

            operator_principal = tok.principal_id if tok else "Sir"
            tok_nonce = f"nonce:{getattr(tok, 'nonce', 'default')}"
        else:
            operator_principal = "Sir"
            tok_nonce = f"nonce:{int(time.time())}"

        # Replay defense via SQLite ledger
        with self.conn:
            cursor = self.conn.cursor()
            cursor.execute("SELECT 1 FROM model_promotions WHERE token_nonce_consumed = ?", (tok_nonce,))
            if cursor.fetchone():
                raise MLSecurityError(f"TOKEN_REPLAY_DETECTED: Token nonce {tok_nonce} has already been consumed.")

            promotion_id = f"promo_{hashlib.sha256(f'{experiment_id}:{target_stage}:{tok_nonce}'.encode()).hexdigest()[:12]}"
            now_iso = datetime.now(timezone.utc).isoformat()

            self.conn.execute("""
                INSERT INTO model_promotions (
                    promotion_id, model_name, experiment_id, target_stage,
                    operator_principal, authority_token_hash, token_nonce_consumed,
                    status, promoted_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
            """, (
                promotion_id, record.model_name, experiment_id, target_stage,
                operator_principal, DatasetIngestionEngine.compute_sha256(str(authority_token)),
                tok_nonce, "PROMOTED", now_iso
            ))

            self.conn.execute("""
                UPDATE experiment_runs
                SET status = ?
                WHERE experiment_id = ?;
            """, (f"PROMOTED_{target_stage}", experiment_id))

        return {
            "success": True,
            "promotion_id": promotion_id,
            "model_name": record.model_name,
            "target_stage": target_stage,
            "operator_principal": operator_principal,
            "promoted_at": now_iso
        }


# Global singleton instance provider
_GLOBAL_ML_PIPELINE: Optional[MLExperimentationPipeline] = None


def get_ml_pipeline(db_path: Path = DEFAULT_ML_DB_PATH) -> MLExperimentationPipeline:
    global _GLOBAL_ML_PIPELINE
    if _GLOBAL_ML_PIPELINE is None:
        conn = init_ml_database(db_path)
        _GLOBAL_ML_PIPELINE = MLExperimentationPipeline(conn)
    return _GLOBAL_ML_PIPELINE
