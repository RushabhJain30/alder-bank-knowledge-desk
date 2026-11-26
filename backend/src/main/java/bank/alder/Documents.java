package bank.alder;

import java.time.LocalDate;
import java.util.List;
import java.util.Map;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;

@Service
class Documents {
    private static final String ACCESS = "(d.audience = 'All' OR d.audience = :audience)";
    private final JdbcClient jdbc;

    Documents(JdbcClient jdbc) { this.jdbc = jdbc; }

    record Hit(String id, String title, String department, LocalDate published,
               boolean current, String snippet, String passageId, String excerpt, double score) {}
    record Document(String id, String title, String department, LocalDate published,
                    boolean current, String body, List<Passage> passages) {}
    record Passage(String id, String excerpt) {}
    private record DocumentRow(String id, String title, String department, LocalDate published,
                               boolean current, String passageId, String excerpt) {}
    record Seed(String id, String title, String department, String audience, LocalDate published,
                boolean current, List<String> passages) {}

    // Each passage is returned with its own stable citation ID.
    List<Hit> search(String query, String department, DemoSessions.Employee employee) {
        return jdbc.sql("""
            WITH terms AS (SELECT plainto_tsquery('english', :query) AS q),
            ranked AS (
              SELECT d.id, d.title, d.department, d.published, d.current,
                     p.id AS passage_id, p.excerpt,
                     ts_rank(p.search_vector, q) + 0.4 * ts_rank(d.title_vector, q) AS score,
                     ts_headline('english', p.excerpt, q,
                        'StartSel=⟦, StopSel=⟧, MaxWords=28, MinWords=8') AS snippet
              FROM documents d JOIN passages p ON p.document_id = d.id CROSS JOIN terms
              WHERE """ + " " + ACCESS + """
                 AND (:department = '' OR d.department = :department)
                 AND (p.search_vector @@ q OR d.title_vector @@ q)
            ),
            best AS (
              SELECT *, row_number() OVER (PARTITION BY id ORDER BY score DESC, passage_id) AS position
              FROM ranked
            )
            SELECT * FROM best WHERE position = 1
            ORDER BY current DESC, score DESC, published DESC, id
            LIMIT 10
            """).params(Map.of("query", query, "department", department, "audience", employee.department()))
            .query(Hit.class).list();
    }

    Document read(String id, DemoSessions.Employee employee) {
        var rows = jdbc.sql("""
            SELECT d.id, d.title, d.department, d.published, d.current,
                   p.id AS passage_id, p.excerpt
            FROM documents d JOIN passages p ON p.document_id = d.id
            WHERE d.id = :id AND
            """ + ACCESS + " ORDER BY p.ordinal")
            .param("id", id).param("audience", employee.department())
            .query(DocumentRow.class).list();
        var first = rows.stream().findFirst()
            .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND));
        var passages = rows.stream().map(row -> new Passage(row.passageId(), row.excerpt())).toList();
        var body = String.join("\n\n", passages.stream().map(Passage::excerpt).toList());
        return new Document(first.id(), first.title(), first.department(), first.published(),
                            first.current(), body, passages);
    }

    @Transactional
    public void ingest(List<Seed> seeds) {
        for (Seed seed : seeds) {
            jdbc.sql("""
                INSERT INTO documents(id, title, department, audience, published, current)
                VALUES (:id, :title, :department, :audience, :published, :current)
                ON CONFLICT (id) DO UPDATE SET title=excluded.title, department=excluded.department,
                    audience=excluded.audience, published=excluded.published, current=excluded.current
                """).params(Map.of("id", seed.id(), "title", seed.title(), "department", seed.department(),
                "audience", seed.audience(), "published", seed.published(), "current", seed.current())).update();
            jdbc.sql("DELETE FROM passages WHERE document_id = :id").param("id", seed.id()).update();
            for (int index = 0; index < seed.passages().size(); index++) {
                jdbc.sql("""
                    INSERT INTO passages(id, document_id, ordinal, excerpt)
                    VALUES (:passageId, :documentId, :ordinal, :excerpt)
                    """).params(Map.of("passageId", seed.id() + "-" + (index + 1), "documentId", seed.id(),
                    "ordinal", index, "excerpt", seed.passages().get(index))).update();
            }
        }
    }
}
