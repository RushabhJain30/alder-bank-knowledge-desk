CREATE TABLE documents (
    id text PRIMARY KEY,
    title text NOT NULL,
    department text NOT NULL CHECK (department IN ('People', 'Technology', 'Payments')),
    audience text NOT NULL CHECK (audience IN ('All', 'People', 'Payments')),
    published date NOT NULL,
    current boolean NOT NULL,
    title_vector tsvector GENERATED ALWAYS AS (to_tsvector('english', title)) STORED
);

CREATE TABLE passages (
    id text PRIMARY KEY,
    document_id text NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    ordinal integer NOT NULL,
    excerpt text NOT NULL CHECK (length(excerpt) > 0),
    search_vector tsvector GENERATED ALWAYS AS (to_tsvector('english', excerpt)) STORED,
    UNIQUE (document_id, ordinal)
);
CREATE INDEX passages_search_idx ON passages USING gin(search_vector);
CREATE INDEX documents_title_idx ON documents USING gin(title_vector);
