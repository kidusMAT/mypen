from django.db import migrations


def sync_dailyprompt_schema(apps, schema_editor):
    connection = schema_editor.connection
    with connection.cursor() as cursor:
        dp_cols = {col.name for col in connection.introspection.get_table_description(cursor, 'newapp_dailyprompt')}
        if 'prompt_text' not in dp_cols:
            cursor.execute("ALTER TABLE newapp_dailyprompt ADD COLUMN prompt_text text NOT NULL DEFAULT ''")
            if 'text' in dp_cols:
                cursor.execute("UPDATE newapp_dailyprompt SET prompt_text = text WHERE prompt_text = ''")
        if 'show_date' not in dp_cols:
            cursor.execute("ALTER TABLE newapp_dailyprompt ADD COLUMN show_date date NULL")
            if 'prompt_date' in dp_cols:
                cursor.execute("UPDATE newapp_dailyprompt SET show_date = prompt_date WHERE show_date IS NULL")
        if 'created_by_id' not in dp_cols:
            cursor.execute("ALTER TABLE newapp_dailyprompt ADD COLUMN created_by_id integer NULL REFERENCES auth_user(id) ON DELETE SET NULL")
        if 'updated_at' not in dp_cols:
            cursor.execute("ALTER TABLE newapp_dailyprompt ADD COLUMN updated_at timestamp with time zone NOT NULL DEFAULT NOW()")

        pr_cols = {col.name for col in connection.introspection.get_table_description(cursor, 'newapp_promptresponse')}
        if 'author_name' not in pr_cols:
            cursor.execute("ALTER TABLE newapp_promptresponse ADD COLUMN author_name varchar(150) NOT NULL DEFAULT 'Anonymous'")
        if 'answer_text' not in pr_cols:
            cursor.execute("ALTER TABLE newapp_promptresponse ADD COLUMN answer_text text NOT NULL DEFAULT ''")
            if 'content' in pr_cols:
                cursor.execute("UPDATE newapp_promptresponse SET answer_text = content WHERE answer_text = ''")


class Migration(migrations.Migration):

    dependencies = [
        ('newapp', '0034_nightissue'),
    ]

    operations = [
        migrations.RunPython(sync_dailyprompt_schema, migrations.RunPython.noop),
    ]
