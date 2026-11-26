package bank.alder;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.core.io.ClassPathResource;
import org.springframework.stereotype.Component;

@Component
class SeedLoader implements ApplicationRunner {
    private final Documents documents;
    private final ObjectMapper mapper;

    SeedLoader(Documents documents, ObjectMapper mapper) {
        this.documents = documents;
        this.mapper = mapper;
    }

    @Override
    public void run(ApplicationArguments arguments) throws Exception {
        try (var input = new ClassPathResource("seed.json").getInputStream()) {
            documents.ingest(mapper.readValue(input, new TypeReference<>() {}));
        }
    }
}
