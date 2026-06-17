-- Create a separate database for self-hosted Langfuse (optional observability profile).
SELECT 'CREATE DATABASE langfuse'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'langfuse')\gexec
