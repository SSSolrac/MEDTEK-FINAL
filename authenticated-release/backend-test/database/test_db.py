from database.database import SessionLocal
from database.models import Upload


def test_database():
    db = SessionLocal()

    try:
        print("=" * 60)
        print("MEDTEK DSS DATABASE WRITE/READ TEST")
        print("=" * 60)

        test_upload = Upload(
            dataset_type="SALES",
            original_filename="TEST_SALES_FILE.xlsx",
            stored_filename="TEST_SALES_FILE.xlsx",
            stored_path="data/uploads/TEST_SALES_FILE.xlsx",
            file_extension=".xlsx",
            file_size_bytes=12345,
            row_count=100,
            status="READY",
            validation_message="Test record only.",
            validation_summary="Database write/read validation.",
            uploaded_by="SYSTEM_TEST",
        )

        db.add(test_upload)
        db.commit()
        db.refresh(test_upload)

        print()
        print("INSERT TEST")
        print(f"Created upload_id: {test_upload.upload_id}")

        retrieved = (
            db.query(Upload)
            .filter(
                Upload.upload_id == test_upload.upload_id
            )
            .first()
        )

        if retrieved is None:
            print("STATUS: FAILED")
            print("Could not retrieve inserted record.")
            return

        print()
        print("READ TEST")
        print(f"Upload ID: {retrieved.upload_id}")
        print(f"Dataset Type: {retrieved.dataset_type}")
        print(f"Filename: {retrieved.original_filename}")
        print(f"Status: {retrieved.status}")

        if (
            retrieved.dataset_type == "SALES"
            and retrieved.original_filename
            == "TEST_SALES_FILE.xlsx"
            and retrieved.status == "READY"
        ):
            print()
            print("READ STATUS: PASS")
        else:
            print()
            print("READ STATUS: FAILED")
            return

        db.delete(retrieved)
        db.commit()

        deleted = (
            db.query(Upload)
            .filter(
                Upload.upload_id == test_upload.upload_id
            )
            .first()
        )

        print()
        print("CLEANUP TEST")

        if deleted is None:
            print("DELETE STATUS: PASS")
        else:
            print("DELETE STATUS: FAILED")
            return

        print()
        print("=" * 60)
        print("STATUS: PASS")
        print(
            "Database insert, read, and delete operations "
            "are working correctly."
        )
        print("=" * 60)

    except Exception as exc:
        db.rollback()

        print()
        print("STATUS: FAILED")
        print(type(exc).__name__)
        print(str(exc))

        raise

    finally:
        db.close()


if __name__ == "__main__":
    test_database()