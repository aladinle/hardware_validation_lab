from django.db import migrations


def install(apps,schema_editor):
    if schema_editor.connection.vendor=='postgresql':
        schema_editor.execute('CREATE TRIGGER immutable_simulation_release BEFORE UPDATE OR DELETE ON lab_simulationrelease FOR EACH ROW EXECUTE FUNCTION lab_execution_evidence_immutable();')


def uninstall(apps,schema_editor):
    if schema_editor.connection.vendor=='postgresql':
        schema_editor.execute('DROP TRIGGER IF EXISTS immutable_simulation_release ON lab_simulationrelease;')


class Migration(migrations.Migration):
    dependencies=[('lab','0009_cancellation_simulationrelease_simulatorstate_and_more')]
    operations=[migrations.RunPython(install,uninstall)]
