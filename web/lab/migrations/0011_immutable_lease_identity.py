from django.db import migrations


def install(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    schema_editor.execute("""
        CREATE FUNCTION lab_lease_identity_guard() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'Retain the original resource lease';
            END IF;
            IF NEW.resource_id IS DISTINCT FROM OLD.resource_id
                OR NEW.attempt_id IS DISTINCT FROM OLD.attempt_id
                OR NEW.epoch IS DISTINCT FROM OLD.epoch
                OR (OLD.released_at IS NOT NULL AND NEW.released_at IS DISTINCT FROM OLD.released_at) THEN
                RAISE EXCEPTION 'Immutable lease identity or release';
            END IF;
            RETURN NEW;
        END;
        $$;
    """)
    schema_editor.execute("""
        CREATE TRIGGER lab_lease_identity BEFORE UPDATE OR DELETE ON lab_lease
        FOR EACH ROW EXECUTE FUNCTION lab_lease_identity_guard();
    """)


def uninstall(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute("DROP TRIGGER IF EXISTS lab_lease_identity ON lab_lease;")
        schema_editor.execute("DROP FUNCTION IF EXISTS lab_lease_identity_guard();")


class Migration(migrations.Migration):
    dependencies = [("lab", "0010_immutable_simulation_release")]
    operations = [migrations.RunPython(install, uninstall)]
