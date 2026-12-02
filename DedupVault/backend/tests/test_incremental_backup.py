
import hashlib

import pytest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.database import Base

from app.models.user import User
from app.models.backup import Backup
from app.models.snapshot import Snapshot
from app.models.chunk import Chunk
from app.models.file_manifest import FileManifest
from app.models.manifest_entry import ManifestEntry
from app.models.activity_log import ActivityLog

from app.services import backup_service, storage


@pytest.fixture
def db_session():
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    TestingSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=test_engine,
    )

    Base.metadata.create_all(bind=test_engine)

    db = TestingSessionLocal()

    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=test_engine)
        test_engine.dispose()


@pytest.fixture
def temporary_chunk_storage(tmp_path, monkeypatch):
    chunk_directory = tmp_path / "chunks"

    monkeypatch.setattr(
        storage,
        "STORAGE_ROOT",
        chunk_directory,
    )

    return chunk_directory


def create_test_user(db_session, email):
    user = User(
        full_name="Incremental Test User",
        email=email,
        hashed_password="test-password-hash",
    )

    db_session.add(user)
    db_session.commit()

    return user


def test_incremental_backup_reuses_unchanged_file_chunks(
    db_session,
    tmp_path,
    temporary_chunk_storage,
):
    user = create_test_user(
        db_session,
        "incremental-test@example.com",
    )

    source_directory = tmp_path / "source"
    source_directory.mkdir()

    file_path = source_directory / "notes.txt"
    file_content = b"DedupVault incremental backup test."

    file_path.write_bytes(file_content)

    full_backup = backup_service.create_backup(
        db=db_session,
        user_id=user.id,
        backup_name="My Documents",
        source_directory=source_directory,
    )

    original_snapshot = (
        db_session.query(Snapshot)
        .filter(Snapshot.backup_id == full_backup.id)
        .first()
    )

    original_chunk_count = db_session.query(Chunk).count()
    original_entry_count = db_session.query(ManifestEntry).count()

    original_reference_count = (
        db_session.query(Chunk.reference_count).scalar()
    )

    incremental_snapshot = (
        backup_service.create_incremental_backup(
            db=db_session,
            backup_id=full_backup.id,
            source_directory=source_directory,
        )
    )

    assert incremental_snapshot.id != original_snapshot.id
    assert incremental_snapshot.snapshot_type == "incremental"

    new_manifest = (
        db_session.query(FileManifest)
        .filter(
            FileManifest.snapshot_id == incremental_snapshot.id
        )
        .first()
    )

    assert new_manifest is not None
    assert new_manifest.relative_path == "notes.txt"
    assert new_manifest.file_hash == (
        original_snapshot.file_manifests[0].file_hash
    )

    assert db_session.query(Chunk).count() == original_chunk_count

    assert (
        db_session.query(ManifestEntry).count()
        == original_entry_count * 2
    )

    assert (
        db_session.query(Chunk.reference_count).scalar()
        == original_reference_count * 2
    )


def test_incremental_backup_processes_modified_file(
    db_session,
    tmp_path,
    temporary_chunk_storage,
):
    user = create_test_user(
        db_session,
        "modified-file-test@example.com",
    )

    source_directory = tmp_path / "source"
    source_directory.mkdir()

    file_path = source_directory / "notes.txt"

    original_content = b"Original DedupVault backup content."
    updated_content = b"DedupVault modified backup content."

    file_path.write_bytes(original_content)

    full_backup = backup_service.create_backup(
        db=db_session,
        user_id=user.id,
        backup_name="Modified File Backup",
        source_directory=source_directory,
    )

    original_snapshot = (
        db_session.query(Snapshot)
        .filter(Snapshot.backup_id == full_backup.id)
        .first()
    )

    original_manifest = (
        db_session.query(FileManifest)
        .filter(
            FileManifest.snapshot_id == original_snapshot.id
        )
        .first()
    )

    original_hash = original_manifest.file_hash

    file_path.write_bytes(updated_content)

    new_snapshot = backup_service.create_incremental_backup(
        db=db_session,
        backup_id=full_backup.id,
        source_directory=source_directory,
    )

    new_manifest = (
        db_session.query(FileManifest)
        .filter(
            FileManifest.snapshot_id == new_snapshot.id,
            FileManifest.relative_path == "notes.txt",
        )
        .first()
    )

    expected_hash = hashlib.sha256(
        updated_content
    ).hexdigest()

    assert new_manifest is not None
    assert new_manifest.file_hash != original_hash
    assert new_manifest.file_hash == expected_hash

    assert original_manifest.file_hash == original_hash

    assert new_snapshot.total_files == 1
    assert new_snapshot.total_size == len(updated_content)

    assert db_session.query(Chunk).count() == 2


def test_incremental_backup_includes_new_file(
    db_session,
    tmp_path,
    temporary_chunk_storage,
):
    user = create_test_user(
        db_session,
        "new-file-test@example.com",
    )

    source_directory = tmp_path / "source"
    source_directory.mkdir()

    original_file = source_directory / "notes.txt"
    original_file.write_bytes(b"Existing file content.")

    full_backup = backup_service.create_backup(
        db=db_session,
        user_id=user.id,
        backup_name="New File Backup",
        source_directory=source_directory,
    )

    # Add a new file after the full backup.
    new_file = source_directory / "report.txt"
    new_content = b"This is a newly added report."

    new_file.write_bytes(new_content)

    new_snapshot = backup_service.create_incremental_backup(
        db=db_session,
        backup_id=full_backup.id,
        source_directory=source_directory,
    )

    manifests = (
        db_session.query(FileManifest)
        .filter(
            FileManifest.snapshot_id == new_snapshot.id
        )
        .all()
    )

    manifest_paths = {
        manifest.relative_path
        for manifest in manifests
    }

    assert manifest_paths == {
        "notes.txt",
        "report.txt",
    }

    new_manifest = next(
        manifest
        for manifest in manifests
        if manifest.relative_path == "report.txt"
    )

    expected_hash = hashlib.sha256(
        new_content
    ).hexdigest()

    assert new_manifest.file_hash == expected_hash
    assert new_snapshot.total_files == 2
    assert new_snapshot.total_size == (
        len(b"Existing file content.") + len(new_content)
    )


def test_incremental_backup_excludes_deleted_file(
    db_session,
    tmp_path,
    temporary_chunk_storage,
):
    user = create_test_user(
        db_session,
        "deleted-file-test@example.com",
    )

    source_directory = tmp_path / "source"
    source_directory.mkdir()

    file_path = source_directory / "temporary.txt"
    file_path.write_bytes(b"This file will be deleted.")

    full_backup = backup_service.create_backup(
        db=db_session,
        user_id=user.id,
        backup_name="Deleted File Backup",
        source_directory=source_directory,
    )

    original_snapshot = (
        db_session.query(Snapshot)
        .filter(Snapshot.backup_id == full_backup.id)
        .first()
    )

    assert original_snapshot.total_files == 1

    # Delete the source file.
    file_path.unlink()

    new_snapshot = backup_service.create_incremental_backup(
        db=db_session,
        backup_id=full_backup.id,
        source_directory=source_directory,
    )

    remaining_manifest = (
        db_session.query(FileManifest)
        .filter(
            FileManifest.snapshot_id == new_snapshot.id
        )
        .first()
    )

    assert remaining_manifest is None
    assert new_snapshot.total_files == 0
    assert new_snapshot.total_size == 0

    # The previous snapshot must remain unchanged.
    assert original_snapshot.total_files == 1
