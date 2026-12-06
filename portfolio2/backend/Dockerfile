# BitAnalyzer Spring 서버 이미지 (Render 배포용)
#
# 1단계(build): Gradle로 실행 파일(jar)을 만들어요. 테스트는 로컬에서 따로 돌려요.
# 2단계(run): jar만 가볍게 담아서 실행해요 (JDK 대신 JRE, 관리자 권한 없는 계정).
#
# 비밀 값은 이미지에 넣지 않아요: application.yml(로컬용)은 .dockerignore로 빼고,
# 배포 설정은 application-prod.yml + Render 환경 변수로만.

FROM eclipse-temurin:17-jdk AS build
WORKDIR /app
COPY gradlew settings.gradle build.gradle ./
COPY gradle ./gradle
# Windows에서 복사해도 줄 끝(\r) 때문에 gradlew가 안 도는 일이 없게
RUN sed -i 's/\r$//' gradlew && chmod +x gradlew
# 라이브러리 먼저 받아 두기 (소스만 바뀌면 이 단계는 캐시를 써서 빌드가 빨라요)
RUN ./gradlew --no-daemon dependencies > /dev/null
COPY src ./src
RUN ./gradlew --no-daemon bootJar -x test

FROM eclipse-temurin:17-jre
WORKDIR /app
RUN useradd --system --uid 10001 app
COPY --from=build /app/build/libs/*.jar app.jar
USER app

ENV SPRING_PROFILES_ACTIVE=prod
# Render 무료 서버 메모리 512MB: 힙 300MB + 나머지(메타스페이스·스레드) 여유
ENV JAVA_TOOL_OPTIONS="-Xmx300m -Xss512k -XX:MaxMetaspaceSize=128m -XX:+UseSerialGC"
EXPOSE 8081
ENTRYPOINT ["java", "-jar", "app.jar"]
