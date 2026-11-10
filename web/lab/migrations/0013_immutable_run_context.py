from django.db import migrations


IMMUTABLE_TABLES = ('lab_batch', 'lab_scheduleoccurrence')


def install(apps, schema_editor):
    if schema_editor.connection.vendor != 'postgresql':
        return
    for table in IMMUTABLE_TABLES:
        schema_editor.execute(
            f'CREATE TRIGGER {table}_immutable BEFORE UPDATE OR DELETE ON {table} '
            'FOR EACH ROW EXECUTE FUNCTION lab_reject_snapshot_change();'
        )
    schema_editor.execute("""
        CREATE FUNCTION lab_job_context_guard() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF (NEW.batch_id, NEW.version_id, NEW.device_id, NEW.expected_id, NEW.actual_id, NEW.parameters, NEW.snapshot)
                IS DISTINCT FROM
               (OLD.batch_id, OLD.version_id, OLD.device_id, OLD.expected_id, OLD.actual_id, OLD.parameters, OLD.snapshot) THEN
                RAISE EXCEPTION 'Immutable accepted job context';
            END IF;
            RETURN NEW;
        END;
        $$;
    """)
    schema_editor.execute("""
        CREATE TRIGGER lab_job_context BEFORE UPDATE ON lab_job
        FOR EACH ROW EXECUTE FUNCTION lab_job_context_guard();
    """)


def uninstall(apps, schema_editor):
    if schema_editor.connection.vendor != 'postgresql':
        return
    schema_editor.execute('DROP TRIGGER IF EXISTS lab_job_context ON lab_job;')
    schema_editor.execute('DROP FUNCTION IF EXISTS lab_job_context_guard();')
    for table in IMMUTABLE_TABLES:
        schema_editor.execute(f'DROP TRIGGER IF EXISTS {table}_immutable ON {table};')


class Migration(migrations.Migration):
    dependencies = [('lab', '0012_retry_and_schedules')]
    operations = [migrations.RunPython(install, uninstall)]
