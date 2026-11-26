package bank.alder;

import java.time.Instant;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.web.server.ResponseStatusException;

@Service
class DemoSessions {
    static final String COOKIE = "alder_session";
    record Employee(String id, String name, String department) {}
    private record Session(Employee employee, Instant expires) {}
    private static final Map<String, Employee> EMPLOYEES = Map.of(
        "maya", new Employee("maya", "Maya Chen", "People"),
        "noah", new Employee("noah", "Noah Patel", "Payments")
    );
    private final Map<String, Session> sessions = new ConcurrentHashMap<>();

    String signIn(String id, String previous) {
        Employee employee = id == null ? null : EMPLOYEES.get(id);
        if (employee == null) throw new ResponseStatusException(HttpStatus.BAD_REQUEST);
        Instant now = Instant.now();
        sessions.values().removeIf(session -> !session.expires().isAfter(now));
        if (previous != null) sessions.remove(previous);
        String token = UUID.randomUUID().toString();
        sessions.put(token, new Session(employee, now.plusSeconds(3600)));
        return token;
    }

    Employee require(String token) {
        Session session = token == null ? null : sessions.get(token);
        if (session == null || !session.expires().isAfter(Instant.now())) {
            throw new ResponseStatusException(HttpStatus.UNAUTHORIZED);
        }
        return session.employee();
    }
}
