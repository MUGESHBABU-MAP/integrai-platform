// Runs once when the local MongoDB data volume is first initialised.
// Creates a least-privilege application user for the IntegrAI database.

const appUsername = process.env.MONGO_APP_USERNAME;
const appPassword = process.env.MONGO_APP_PASSWORD;
const appDatabase = process.env.MONGO_DATABASE;

if (!appUsername || !appPassword || !appDatabase) {
  throw new Error(
    "MONGO_APP_USERNAME, MONGO_APP_PASSWORD and MONGO_DATABASE must be set for MongoDB initialisation.",
  );
}

const applicationDb = db.getSiblingDB(appDatabase);

if (applicationDb.getUser(appUsername)) {
  print(`Application user '${appUsername}' already exists; leaving it unchanged.`);
} else {
  applicationDb.createUser({
    user: appUsername,
    pwd: appPassword,
    roles: [{ role: "readWrite", db: appDatabase }],
  });
  print(`Created application user '${appUsername}' for database '${appDatabase}'.`);
}
